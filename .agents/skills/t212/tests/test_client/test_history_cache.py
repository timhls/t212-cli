import json
from collections.abc import Generator
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock, patch

import pytest
from t212_cli.client.history_cache import (
    _PAGE_SIZE,
    Manifest,
    cache_dir,
    fetch_history,
    load_manifest,
    read_jsonl,
)
from t212_cli.models import (
    HistoricalOrder,
    HistoryDividendItem,
    HistoryTransactionItem,
    ReportResponse,
    Status2,
)

LIVE = "https://live.trading212.com/api/v0"


@pytest.fixture
def cache(tmp_path: Path) -> Generator[Path, None, None]:
    """Point the cache at a temp dir (restores env afterwards)."""
    with patch.dict("os.environ", {"T212_CACHE_DIR": str(tmp_path / "cache")}):
        yield tmp_path / "cache"


def _order(
    oid: int, filled_at: str, ticker: str = "EXAMPLE_EQ", side: str = "BUY"
) -> HistoricalOrder:
    return HistoricalOrder.model_validate(
        {
            "order": {
                "id": oid,
                "ticker": ticker,
                "side": side,
                "createdAt": filled_at,
                "status": "FILLED",
            },
            "fill": {
                "id": oid + 1,
                "quantity": 1.0,
                "price": 10.0,
                "filledAt": filled_at,
            },
        }
    )


def _tx(
    ts: str, amount: float, ref: str, kind: str = "DEPOSIT"
) -> HistoryTransactionItem:
    return HistoryTransactionItem.model_validate(
        {"type": kind, "amount": amount, "dateTime": ts, "reference": ref}
    )


def _div(ts: str, ticker: str = "VUAA_EQ") -> HistoryDividendItem:
    return HistoryDividendItem.model_validate(
        {"ticker": ticker, "amount": 1.5, "paidOn": ts, "reference": f"r-{ts}"}
    )


def _client(
    orders: list[HistoricalOrder],
    txs: list[HistoryTransactionItem],
    divs: list[HistoryDividendItem],
    base_url: str = LIVE,
) -> MagicMock:
    client = MagicMock()
    client.base_url = base_url
    client.iter_all_orders.return_value = iter(orders)
    client.iter_all_transactions.return_value = iter(txs)
    client.iter_all_dividends.return_value = iter(divs)
    return client


def test_fresh_fetch_writes_items_and_manifest(cache: Path) -> None:
    orders = [_order(1, "2026-05-02T10:00:00Z"), _order(3, "2026-05-01T10:00:00Z")]
    txs = [_tx("2026-05-03T00:00:00Z", 0.08, "a", "INTEREST_ON_FREE_CASH")]
    divs = [_div("2026-04-30T00:00:00Z")]
    client = _client(orders, txs, divs)

    result = fetch_history(client, include_exports=False)  # type: ignore[arg-type]

    assert result.endpoints["orders"].total == 2
    assert result.endpoints["orders"].fetched == 2
    assert result.endpoints["orders"].newest == "2026-05-02T10:00:00Z"
    assert result.endpoints["orders"].oldest == "2026-05-01T10:00:00Z"
    lines = list(read_jsonl(cache / "orders.jsonl"))
    assert [ln["order"]["id"] for ln in lines] == [1, 3]
    assert json.loads((cache / "transactions.jsonl").read_text())["type"] == (
        "INTEREST_ON_FREE_CASH"
    )
    manifest = load_manifest(cache)
    assert manifest.baseUrl == LIVE
    assert manifest.endpoints["transactions"].count == 1


def test_incremental_fetch_prepends_only_new_items(cache: Path) -> None:
    old = [_order(3, "2026-05-01T10:00:00Z"), _order(5, "2026-04-30T10:00:00Z")]
    fetch_history(_client(old, [], []), include_exports=False)  # type: ignore[arg-type]

    newer = (
        [_order(1, "2026-05-02T10:00:00Z")] + old + [_order(9, "2026-04-29T10:00:00Z")]
    )
    result = fetch_history(
        _client(newer, [], []),  # type: ignore[arg-type]
        endpoints=("orders",),
        include_exports=False,
    )

    stats = result.endpoints["orders"]
    assert stats.fetched == 1
    assert stats.skipped == 2
    assert stats.total == 3
    lines = list(read_jsonl(cache / "orders.jsonl"))
    assert [ln["order"]["id"] for ln in lines] == [1, 3, 5]
    assert load_manifest(cache).endpoints["orders"].newest == "2026-05-02T10:00:00Z"


def test_full_flag_ignores_cache(cache: Path) -> None:
    fetch_history(
        _client([_order(3, "2026-05-01T10:00:00Z")], [], []), include_exports=False
    )  # type: ignore[arg-type]

    result = fetch_history(
        _client([_order(3, "2026-05-01T10:00:00Z")], [], []),  # type: ignore[arg-type]
        endpoints=("orders",),
        include_exports=False,
        full=True,
    )

    assert result.endpoints["orders"].fetched == 1
    assert result.endpoints["orders"].skipped == 0


def test_incremental_stops_after_a_full_page_of_known_items(cache: Path) -> None:
    """A fully-cached endpoint must not be drained page by page.

    Without the early stop a no-op refresh costs the whole history at
    6 req/min (40 pages ≈ 2 min for transactions alone).
    """
    cached = [_order(i, f"2026-05-01T10:00:{59 - i:02d}Z") for i in range(60)]
    fetch_history(_client(cached, [], []), include_exports=False)  # type: ignore[arg-type]

    # API returns the same 60 items plus 200 older ones we never had.
    api_items = cached + [_order(1000 + i, "2026-01-01T10:00:00Z") for i in range(200)]
    client = _client(api_items, [], [])
    consumed = {"n": 0}
    original = client.iter_all_orders.return_value

    def counting_iter() -> Any:
        for item in original:
            consumed["n"] += 1
            yield item

    client.iter_all_orders.return_value = counting_iter()
    result = fetch_history(
        client,  # type: ignore[arg-type]
        endpoints=("orders",),
        include_exports=False,
    )

    assert result.endpoints["orders"].fetched == 0
    assert result.endpoints["orders"].skipped == _PAGE_SIZE
    # 50 known items stop the run; the 200 older ones are never requested.
    assert consumed["n"] == _PAGE_SIZE
    assert result.endpoints["orders"].total == 60


def test_base_url_mismatch_requires_full(cache: Path) -> None:
    fetch_history(_client([], [], []), include_exports=False)  # type: ignore[arg-type]
    demo = _client([], [], [], base_url="https://demo.trading212.com/api/v0")

    with pytest.raises(RuntimeError, match="Re-run with --full"):
        fetch_history(demo, include_exports=False)  # type: ignore[arg-type]


def test_export_years_follow_oldest_order(cache: Path) -> None:
    orders = [_order(1, "2026-01-02T10:00:00Z"), _order(2, "2025-03-01T10:00:00Z")]
    client = _client(orders, [], [])
    links = {
        2025: ReportResponse(
            reportId=1, status=Status2.Finished, downloadLink="https://x/2025.csv"
        ),
        2026: ReportResponse(
            reportId=2, status=Status2.Finished, downloadLink="https://x/2026.csv"
        ),
    }
    client.request_historical_export.side_effect = lambda req: MagicMock(
        reportId=req.timeFrom.year  # type: ignore[attr-defined]
    )
    client.wait_for_report.side_effect = lambda rid, timeout: links[rid]

    with patch("t212_cli.client.history_cache.httpx.get") as mock_get:
        mock_get.return_value = MagicMock(
            text="Action,Time\n", raise_for_status=lambda: None
        )
        result = fetch_history(client)  # type: ignore[arg-type]

    assert sorted(p.name for p in result.exports) == [
        "export_2025.csv",
        "export_2026.csv",
    ]
    assert (cache / "exports" / "export_2026.csv").read_text() == "Action,Time\n"
    assert load_manifest(cache).exportYears == [2025, 2026]


def test_current_year_export_is_always_refreshed(cache: Path) -> None:
    (cache / "exports").mkdir(parents=True)
    (cache / "exports" / "export_2026.csv").write_text("old")
    orders = [_order(1, "2026-02-01T10:00:00Z")]
    client = _client(orders, [], [])
    client.request_historical_export.return_value = MagicMock(reportId=7)
    client.wait_for_report.return_value = ReportResponse(
        reportId=7, status=Status2.Finished, downloadLink="https://x/2026.csv"
    )

    with patch("t212_cli.client.history_cache.httpx.get") as mock_get:
        mock_get.return_value = MagicMock(text="new", raise_for_status=lambda: None)
        fetch_history(client)  # type: ignore[arg-type]

    assert (cache / "exports" / "export_2026.csv").read_text() == "new"


def test_cache_dir_env_override(tmp_path: Path) -> None:
    with patch.dict("os.environ", {"T212_CACHE_DIR": str(tmp_path)}):
        assert cache_dir() == tmp_path


def test_manifest_roundtrip(cache: Path) -> None:
    m = Manifest(baseUrl=LIVE, exportYears=[2026])
    m.endpoints["orders"] = MagicMock(count=3, newest="a", oldest="b", fetchedAt="c")
    # EndpointCheckpoint is a pydantic model; validate via dump
    from t212_cli.client.history_cache import EndpointCheckpoint, save_manifest

    m.endpoints["orders"] = EndpointCheckpoint(count=3, newest="a", oldest="b")
    cache.mkdir(parents=True)
    save_manifest(cache, m)
    loaded = load_manifest(cache)
    assert loaded.baseUrl == LIVE
    assert loaded.endpoints["orders"].count == 3


def test_unknown_transaction_type_passes_through() -> None:
    item = HistoryTransactionItem.model_validate(
        {"type": "SOMETHING_NEW", "amount": 1.0}
    )
    assert item.type == "SOMETHING_NEW"


def test_known_transaction_types_map_to_enum() -> None:
    from t212_cli.models import Type2

    assert HistoryTransactionItem.model_validate({"type": "LENDING_INTEREST"}).type is (
        Type2.LENDING_INTEREST
    )
    assert (
        HistoryTransactionItem.model_validate({"type": "SPENDING_CASHBACK"}).type
        is Type2.SPENDING_CASHBACK
    )
