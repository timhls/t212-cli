"""Local, git-ignored cache of the full Trading 212 history.

The Public API exposes the account history only through cursor-paginated
endpoints with a 6 req/min limit, so a full backfill takes the better part of
an hour. This module stores the result under ``.t212-cache/`` (JSON Lines,
one raw API item per line) and lets later runs fetch only what is new.

Layout::

    .t212-cache/
    ├── manifest.json      # per-endpoint checkpoint + base_url
    ├── orders.jsonl       # {order, fill} items (newest first)
    ├── transactions.jsonl
    ├── dividends.jsonl
    └── exports/export_<year>.csv

Nothing here interprets the data; it is a byte-faithful store for the tax
and reporting code to consume.
"""

import json
import os
from collections.abc import Callable, Iterator
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal

import httpx
from pydantic import BaseModel
from t212_cli.client.base import Trading212Client
from t212_cli.models import PublicReportRequest, ReportDataIncluded

Endpoint = Literal["orders", "transactions", "dividends"]
ALL_ENDPOINTS: tuple[Endpoint, ...] = ("orders", "transactions", "dividends")

# The history endpoints return at most 50 items per page (spec); a full page
# of already-cached items marks the point where a refresh can stop.
_PAGE_SIZE = 50

# .../t212-cli/.agents/skills/t212/scripts/t212_cli/client/history_cache.py
# -> repo root is parents[6]
DEFAULT_CACHE_DIR = Path(__file__).resolve().parents[6] / ".t212-cache"

ProgressCallback = Callable[[str, int, int], None]


def cache_dir() -> Path:
    """Cache location: ``T212_CACHE_DIR`` or ``.t212-cache/`` at the repo root."""
    override = os.environ.get("T212_CACHE_DIR")
    return Path(override).expanduser() if override else DEFAULT_CACHE_DIR


class EndpointCheckpoint(BaseModel):
    """What has been fetched for one endpoint so far."""

    count: int = 0
    newest: str | None = None
    oldest: str | None = None
    fetchedAt: str | None = None


class Manifest(BaseModel):
    """Top-level checkpoint file; guards against mixing demo and live data."""

    baseUrl: str | None = None
    endpoints: dict[str, EndpointCheckpoint] = {}
    exportYears: list[int] = []


@dataclass
class FetchStats:
    """Per-endpoint outcome of a run."""

    fetched: int = 0
    skipped: int = 0
    total: int = 0
    newest: str | None = None
    oldest: str | None = None


@dataclass
class FetchResult:
    """Summary of a ``fetch_history`` run for the CLI to print."""

    cache_dir: Path
    base_url: str
    endpoints: dict[str, FetchStats] = field(default_factory=dict)
    exports: list[Path] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


def _ts_of(endpoint: Endpoint, item: dict[str, Any]) -> str:
    """Sort key of a raw item: the API's own event timestamp (ISO 8601, UTC)."""
    if endpoint == "orders":
        order = item.get("order") or {}
        fill = item.get("fill") or {}
        return fill.get("filledAt") or order.get("createdAt") or ""
    if endpoint == "transactions":
        return item.get("dateTime") or ""
    return item.get("paidOn") or ""


def _atomic_write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    tmp.replace(path)


def _write_jsonl(path: Path, items: list[dict[str, Any]]) -> None:
    lines = [json.dumps(i, ensure_ascii=False) for i in items]
    _atomic_write(path, "\n".join(lines) + ("\n" if lines else ""))


def read_jsonl(path: Path) -> Iterator[dict[str, Any]]:
    """Yield cached items in file order (newest first)."""
    if not path.exists():
        return
    with path.open(encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if line:
                yield json.loads(line)


def load_manifest(cache: Path) -> Manifest:
    path = cache / "manifest.json"
    if not path.exists():
        return Manifest()
    return Manifest.model_validate(json.loads(path.read_text(encoding="utf-8")))


def save_manifest(cache: Path, manifest: Manifest) -> None:
    _atomic_write(
        cache / "manifest.json",
        json.dumps(manifest.model_dump(mode="json"), indent=2) + "\n",
    )


def _iter_endpoint(client: Trading212Client, endpoint: Endpoint) -> Iterator[BaseModel]:
    if endpoint == "orders":
        yield from client.iter_all_orders()
    elif endpoint == "transactions":
        yield from client.iter_all_transactions()
    else:
        yield from client.iter_all_dividends()


def _fetch_endpoint(
    client: Trading212Client,
    endpoint: Endpoint,
    existing: list[dict[str, Any]],
    *,
    full: bool,
    on_progress: ProgressCallback | None,
) -> FetchStats:
    """Fetch one endpoint, stopping at the first fully-known page.

    ``existing`` is the cached content in file order (newest first). New
    items are prepended so the file stays in API order. A page is "known"
    once every item's timestamp is <= the cached newest timestamp AND the
    item itself is already present (matched by timestamp + identity), so a
    day with many entries is not cut off mid-way.
    """
    known_keys = {_item_key(endpoint, i) for i in existing}
    newest_cached = _ts_of(endpoint, existing[0]) if existing else ""

    fresh: list[dict[str, Any]] = []
    stats = FetchStats()
    pages = 0
    consecutive_known = 0
    for model in _iter_endpoint(client, endpoint):
        raw = model.model_dump(mode="json")
        ts = _ts_of(endpoint, raw)
        key = _item_key(endpoint, raw)
        is_known = (
            not full
            and bool(newest_cached)
            and ts <= newest_cached
            and key in known_keys
        )
        if is_known:
            stats.skipped += 1
            consecutive_known += 1
            # One full page (the API's max page size) of only-known items means
            # everything older is cached too; stop instead of draining the
            # whole history at 6 req/min.
            if consecutive_known >= _PAGE_SIZE:
                break
            continue
        if consecutive_known:
            # We passed through the known region; the API is descending, so
            # anything after this point is older than what we already have.
            break
        fresh.append(raw)
        stats.fetched += 1
        if len(fresh) % 50 == 0 and on_progress:
            pages += 1
            on_progress(endpoint, pages, stats.fetched)

    merged = fresh + existing
    _write_jsonl(cache_dir() / f"{endpoint}.jsonl", merged)

    stats.total = len(merged)
    stats.newest = _ts_of(endpoint, merged[0]) if merged else None
    stats.oldest = _ts_of(endpoint, merged[-1]) if merged else None
    return stats


def _item_key(endpoint: Endpoint, item: dict[str, Any]) -> tuple[str, ...]:
    """Stable identity of an item across runs (no single unique id exists)."""
    ts = _ts_of(endpoint, item)
    if endpoint == "orders":
        order = item.get("order") or {}
        fill = item.get("fill") or {}
        return (ts, str(order.get("id")), str(fill.get("id")), str(order.get("ticker")))
    if endpoint == "transactions":
        return (ts, str(item.get("reference")), str(item.get("type")))
    return (ts, str(item.get("ticker")), str(item.get("reference")))


def _export_years(orders: list[dict[str, Any]]) -> list[int]:
    """Years from the oldest order up to the current year."""
    years = sorted(
        int(ts[:4]) for ts in (_ts_of("orders", o) for o in orders) if len(ts) >= 4
    )
    if not years:
        return []
    this_year = datetime.now(UTC).year
    return list(range(years[0], this_year + 1))


def _fetch_exports(
    client: Trading212Client, years: list[int], *, full: bool, poll_timeout: float
) -> list[Path]:
    """Download one CSV report per year; the current year is always refreshed."""
    out_dir = cache_dir() / "exports"
    out_dir.mkdir(parents=True, exist_ok=True)
    this_year = datetime.now(UTC).year
    done: list[Path] = []
    for year in years:
        target = out_dir / f"export_{year}.csv"
        if target.exists() and not full and year != this_year:
            done.append(target)
            continue
        request = PublicReportRequest(
            timeFrom=datetime(year, 1, 1, tzinfo=UTC),
            timeTo=datetime(year, 12, 31, 23, 59, 59, tzinfo=UTC),
            dataIncluded=ReportDataIncluded(
                includeOrders=True,
                includeDividends=True,
                includeTransactions=True,
                includeInterest=True,
            ),
        )
        enqueued = client.request_historical_export(request)
        finished = client.wait_for_report(enqueued.reportId or 0, timeout=poll_timeout)
        if not finished.downloadLink:
            raise RuntimeError(f"Report {year} finished without a download link")
        resp = httpx.get(finished.downloadLink, timeout=120)
        resp.raise_for_status()
        _atomic_write(target, resp.text)
        done.append(target)
    return done


def fetch_history(
    client: Trading212Client,
    *,
    endpoints: tuple[Endpoint, ...] = ALL_ENDPOINTS,
    include_exports: bool = True,
    full: bool = False,
    poll_timeout: float = 600.0,
    on_progress: ProgressCallback | None = None,
) -> FetchResult:
    """Fill/refresh the local cache and return a summary.

    Raises ``RuntimeError`` when the cache was written from a different
    ``base_url`` (demo vs live) unless ``full`` is set.
    """
    cache = cache_dir()
    cache.mkdir(parents=True, exist_ok=True)
    manifest = load_manifest(cache)
    result = FetchResult(cache_dir=cache, base_url=client.base_url)

    if manifest.baseUrl and manifest.baseUrl != client.base_url and not full:
        raise RuntimeError(
            f"Cache was written from {manifest.baseUrl}, client uses "
            f"{client.base_url}. Re-run with --full to rebuild."
        )
    if full:
        manifest = Manifest()

    for endpoint in endpoints:
        path = cache / f"{endpoint}.jsonl"
        existing = [] if full else list(read_jsonl(path))
        stats = _fetch_endpoint(
            client, endpoint, existing, full=full, on_progress=on_progress
        )
        result.endpoints[endpoint] = stats
        manifest.endpoints[endpoint] = EndpointCheckpoint(
            count=stats.total,
            newest=stats.newest,
            oldest=stats.oldest,
            fetchedAt=datetime.now(UTC).isoformat(),
        )
        manifest.baseUrl = client.base_url
        save_manifest(cache, manifest)

    if include_exports:
        orders = list(read_jsonl(cache / "orders.jsonl"))
        years = _export_years(orders)
        result.exports = _fetch_exports(
            client, years, full=full, poll_timeout=poll_timeout
        )
        manifest.exportYears = years
        save_manifest(cache, manifest)

    return result


def stats_to_dict(result: FetchResult) -> dict[str, Any]:
    """JSON-friendly view of a result (for tests and machine output)."""
    return {
        "cache_dir": str(result.cache_dir),
        "base_url": result.base_url,
        "endpoints": {k: asdict(v) for k, v in result.endpoints.items()},
        "exports": [str(p) for p in result.exports],
        "warnings": result.warnings,
    }
