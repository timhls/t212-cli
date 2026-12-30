import os
from typing import Any, Generator
from unittest.mock import MagicMock, patch

import pytest
from t212_cli.cli.main import app
from typer.testing import CliRunner

runner = CliRunner()


@pytest.fixture
def mock_env() -> Generator[None, None, None]:
    with patch.dict(os.environ, {"T212_API_KEY_ID": "test", "T212_SECRET_KEY": "test"}):
        yield


@pytest.fixture
def mock_client() -> Generator[MagicMock, None, None]:
    with patch("t212_cli.cli.main.get_client") as mock:
        client = MagicMock()
        mock.return_value = client
        yield client


def test_missing_env_vars() -> None:
    with patch.dict(os.environ, clear=True):
        result = runner.invoke(app, ["account", "summary"])
        assert result.exit_code == 1
        assert "Error:" in result.stdout


def test_account_summary(mock_env: None, mock_client: MagicMock) -> None:
    mock_model = MagicMock()
    mock_model.model_dump_json.return_value = '{"id": "1"}'
    mock_client.get_account_summary.return_value = mock_model

    result = runner.invoke(app, ["account", "summary"])
    assert result.exit_code == 0
    assert "1" in result.stdout


def test_account_summary_error(mock_env: None, mock_client: MagicMock) -> None:
    mock_client.get_account_summary.side_effect = Exception("API Error")
    result = runner.invoke(app, ["account", "summary"])
    assert result.exit_code == 0
    assert "Error fetching account summary" in result.stdout


def test_positions_list(mock_env: None, mock_client: MagicMock) -> None:
    mock_model = MagicMock()
    mock_model.model_dump.return_value = {"ticker": "AAPL"}
    mock_client.get_positions.return_value = [mock_model]

    result = runner.invoke(app, ["positions", "list", "--ticker", "AAPL"])
    assert result.exit_code == 0
    assert "AAPL" in result.stdout


def test_positions_list_error(mock_env: None, mock_client: MagicMock) -> None:
    mock_client.get_positions.side_effect = Exception("API Error")
    result = runner.invoke(app, ["positions", "list"])
    assert result.exit_code == 0
    assert "Error fetching positions" in result.stdout


def test_history_dividends(mock_env: None, mock_client: MagicMock) -> None:
    mock_model = MagicMock()
    mock_model.model_dump_json.return_value = '{"items": []}'
    mock_client.get_historical_dividends.return_value = mock_model

    result = runner.invoke(app, ["history", "dividends"])
    assert result.exit_code == 0
    assert "items" in result.stdout


def test_history_dividends_error(mock_env: None, mock_client: MagicMock) -> None:
    mock_client.get_historical_dividends.side_effect = Exception("API Error")
    result = runner.invoke(app, ["history", "dividends"])
    assert result.exit_code == 0
    assert "Error" in result.stdout


def test_history_orders(mock_env: None, mock_client: MagicMock) -> None:
    mock_model = MagicMock()
    mock_model.model_dump_json.return_value = '{"items": []}'
    mock_client.get_historical_orders.return_value = mock_model

    result = runner.invoke(app, ["history", "orders"])
    assert result.exit_code == 0


def test_history_orders_error(mock_env: None, mock_client: MagicMock) -> None:
    mock_client.get_historical_orders.side_effect = Exception("API Error")
    result = runner.invoke(app, ["history", "orders"])
    assert result.exit_code == 0


def test_history_transactions(mock_env: None, mock_client: MagicMock) -> None:
    mock_model = MagicMock()
    mock_model.model_dump_json.return_value = '{"items": []}'
    mock_client.get_historical_transactions.return_value = mock_model

    result = runner.invoke(app, ["history", "transactions"])
    assert result.exit_code == 0


def test_history_transactions_error(mock_env: None, mock_client: MagicMock) -> None:
    mock_client.get_historical_transactions.side_effect = Exception("API Error")
    result = runner.invoke(app, ["history", "transactions"])
    assert result.exit_code == 0


def test_metadata_exchanges(mock_env: None, mock_client: MagicMock) -> None:
    mock_model = MagicMock()
    mock_model.model_dump.return_value = {"id": 1}
    mock_client.get_exchanges.return_value = [mock_model]

    result = runner.invoke(app, ["metadata", "exchanges"])
    assert result.exit_code == 0


def test_metadata_exchanges_error(mock_env: None, mock_client: MagicMock) -> None:
    mock_client.get_exchanges.side_effect = Exception("API Error")
    result = runner.invoke(app, ["metadata", "exchanges"])
    assert result.exit_code == 0


def test_metadata_instruments(mock_env: None, mock_client: MagicMock) -> None:
    mock_model = MagicMock()
    mock_model.model_dump.return_value = {"ticker": "AAPL"}
    mock_client.get_instruments.return_value = [mock_model]

    result = runner.invoke(app, ["metadata", "instruments"])
    assert result.exit_code == 0


def test_metadata_instruments_error(mock_env: None, mock_client: MagicMock) -> None:
    mock_client.get_instruments.side_effect = Exception("API Error")
    result = runner.invoke(app, ["metadata", "instruments"])
    assert result.exit_code == 0


def test_orders_list(mock_env: None, mock_client: MagicMock) -> None:
    mock_client.get_orders.return_value = []
    result = runner.invoke(app, ["orders", "list"])
    assert result.exit_code == 0


def test_orders_list_error(mock_env: None, mock_client: MagicMock) -> None:
    mock_client.get_orders.side_effect = Exception("API Error")
    result = runner.invoke(app, ["orders", "list"])
    assert result.exit_code == 0


def test_orders_get(mock_env: None, mock_client: MagicMock) -> None:
    mock_model = MagicMock()
    mock_model.model_dump_json.return_value = '{"id": 1}'
    mock_client.get_order_by_id.return_value = mock_model

    result = runner.invoke(app, ["orders", "get", "1"])
    assert result.exit_code == 0


def test_orders_get_error(mock_env: None, mock_client: MagicMock) -> None:
    mock_client.get_order_by_id.side_effect = Exception("API Error")
    result = runner.invoke(app, ["orders", "get", "1"])
    assert result.exit_code == 0


def test_orders_cancel(mock_env: None, mock_client: MagicMock) -> None:
    mock_client.cancel_order.return_value = None
    result = runner.invoke(app, ["orders", "cancel", "1"])
    assert result.exit_code == 0


def test_orders_cancel_error(mock_env: None, mock_client: MagicMock) -> None:
    mock_client.cancel_order.side_effect = Exception("API Error")
    result = runner.invoke(app, ["orders", "cancel", "1"])
    assert result.exit_code == 0


def test_orders_market(mock_env: None, mock_client: MagicMock) -> None:
    mock_model = MagicMock()
    mock_model.model_dump_json.return_value = '{"id": 1}'
    mock_client.place_market_order.return_value = mock_model

    result = runner.invoke(app, ["orders", "market", "AAPL", "1.0"])
    assert result.exit_code == 0


def test_orders_market_error(mock_env: None, mock_client: MagicMock) -> None:
    mock_client.place_market_order.side_effect = Exception("API Error")
    result = runner.invoke(app, ["orders", "market", "AAPL", "1.0"])
    assert result.exit_code == 0


def test_orders_limit(mock_env: None, mock_client: MagicMock) -> None:
    mock_model = MagicMock()
    mock_model.model_dump_json.return_value = '{"id": 1}'
    mock_client.place_limit_order.return_value = mock_model

    result = runner.invoke(app, ["orders", "limit", "AAPL", "1.0", "180.5"])
    assert result.exit_code == 0
    mock_client.place_limit_order.assert_called_once()
    req = mock_client.place_limit_order.call_args.args[0]
    assert req.ticker == "AAPL"
    assert req.quantity == 1.0
    assert req.limitPrice == 180.5


def test_orders_limit_error(mock_env: None, mock_client: MagicMock) -> None:
    mock_client.place_limit_order.side_effect = Exception("API Error")
    result = runner.invoke(app, ["orders", "limit", "AAPL", "1.0", "180.5"])
    assert result.exit_code == 0
    assert "Error" in result.stdout


def test_orders_stop(mock_env: None, mock_client: MagicMock) -> None:
    mock_model = MagicMock()
    mock_model.model_dump_json.return_value = '{"id": 1}'
    mock_client.place_stop_order.return_value = mock_model

    # Negative quantity requires "--" so Click doesn't treat -1.0 as an option
    result = runner.invoke(app, ["orders", "stop", "--", "AAPL", "-1.0", "170"])
    assert result.exit_code == 0
    req = mock_client.place_stop_order.call_args.args[0]
    assert req.quantity == -1.0
    assert req.stopPrice == 170


def test_orders_stop_error(mock_env: None, mock_client: MagicMock) -> None:
    mock_client.place_stop_order.side_effect = Exception("API Error")
    result = runner.invoke(app, ["orders", "stop", "--", "AAPL", "-1.0", "170"])
    assert result.exit_code == 0
    assert "Error" in result.stdout


def test_orders_stop_limit(mock_env: None, mock_client: MagicMock) -> None:
    mock_model = MagicMock()
    mock_model.model_dump_json.return_value = '{"id": 1}'
    mock_client.place_stop_limit_order.return_value = mock_model

    result = runner.invoke(
        app, ["orders", "stop-limit", "--", "AAPL", "-1.0", "170", "169.5"]
    )
    assert result.exit_code == 0
    req = mock_client.place_stop_limit_order.call_args.args[0]
    assert req.stopPrice == 170
    assert req.limitPrice == 169.5


def test_orders_stop_limit_error(mock_env: None, mock_client: MagicMock) -> None:
    mock_client.place_stop_limit_order.side_effect = Exception("API Error")
    result = runner.invoke(
        app, ["orders", "stop-limit", "--", "AAPL", "-1.0", "170", "169.5"]
    )
    assert result.exit_code == 0
    assert "Error" in result.stdout


def test_history_exports_list(mock_env: None, mock_client: MagicMock) -> None:
    mock_model = MagicMock()
    mock_model.model_dump_json.return_value = '{"reportId": 42, "status": "Finished"}'
    mock_client.get_historical_exports.return_value = [mock_model]

    result = runner.invoke(app, ["history", "exports", "list"])
    assert result.exit_code == 0


def test_history_exports_list_error(mock_env: None, mock_client: MagicMock) -> None:
    mock_client.get_historical_exports.side_effect = Exception("API Error")
    result = runner.invoke(app, ["history", "exports", "list"])
    assert result.exit_code == 0
    assert "Error" in result.stdout


def test_history_exports_request(mock_env: None, mock_client: MagicMock) -> None:
    """Non-waiting export request just enqueues and prints reportId."""
    mock_enqueued = MagicMock()
    mock_enqueued.reportId = 42
    mock_client.request_historical_export.return_value = mock_enqueued

    result = runner.invoke(
        app,
        [
            "history",
            "exports",
            "request",
            "2024-01-01T00:00:00Z",
            "2024-12-31T23:59:59Z",
        ],
    )
    assert result.exit_code == 0
    assert "42" in result.stdout
    mock_client.request_historical_export.assert_called_once()
    # Should NOT poll since --wait was not passed
    mock_client.wait_for_report.assert_not_called()


def test_history_exports_request_with_wait(
    mock_env: None,
    mock_client: MagicMock,
) -> None:
    """--wait polls and prints downloadLink.

    Regression: the finished report carries AwareDatetime fields; a plain
    ``model_dump`` used to raise "Object of type datetime is not JSON
    serializable" here.
    """
    mock_enqueued = MagicMock()
    mock_enqueued.reportId = 42
    mock_client.request_historical_export.return_value = mock_enqueued

    from datetime import UTC, datetime

    from t212_cli.models import ReportResponse, Status2

    mock_client.wait_for_report.return_value = ReportResponse(
        reportId=42,
        status=Status2.Finished,
        downloadLink="https://example.com/r.csv",
        timeFrom=datetime(2024, 1, 1, tzinfo=UTC),
        timeTo=datetime(2024, 12, 31, 23, 59, 59, tzinfo=UTC),
    )

    result = runner.invoke(
        app,
        [
            "history",
            "exports",
            "request",
            "2024-01-01T00:00:00Z",
            "2024-12-31T23:59:59Z",
            "--wait",
        ],
    )
    assert result.exit_code == 0
    assert "Error" not in result.stdout
    mock_client.wait_for_report.assert_called_once_with(42, timeout=300.0)
    assert "https://example.com/r.csv" in result.stdout
    assert "2024-01-01" in result.stdout


def test_history_exports_request_error(
    mock_env: None,
    mock_client: MagicMock,
) -> None:
    mock_client.request_historical_export.side_effect = Exception("API Error")
    result = runner.invoke(
        app,
        [
            "history",
            "exports",
            "request",
            "2024-01-01T00:00:00Z",
            "2024-12-31T23:59:59Z",
        ],
    )
    assert result.exit_code == 0
    assert "Error" in result.stdout


def test_pies_list(mock_env: None, mock_client: MagicMock) -> None:
    mock_client.get_pies.return_value = []
    result = runner.invoke(app, ["pies", "list"])
    assert result.exit_code == 0


def test_pies_list_error(mock_env: None, mock_client: MagicMock) -> None:
    mock_client.get_pies.side_effect = Exception("API Error")
    result = runner.invoke(app, ["pies", "list"])
    assert result.exit_code == 0


def test_pies_get(mock_env: None, mock_client: MagicMock) -> None:
    mock_model = MagicMock()
    mock_model.model_dump_json.return_value = '{"id": 1}'
    mock_client.get_pie_by_id.return_value = mock_model

    result = runner.invoke(app, ["pies", "get", "1"])
    assert result.exit_code == 0


def test_pies_get_error(mock_env: None, mock_client: MagicMock) -> None:
    mock_client.get_pie_by_id.side_effect = Exception("API Error")
    result = runner.invoke(app, ["pies", "get", "1"])
    assert result.exit_code == 0


def test_pies_delete(mock_env: None, mock_client: MagicMock) -> None:
    mock_client.delete_pie.return_value = None
    result = runner.invoke(app, ["pies", "delete", "1"])
    assert result.exit_code == 0


def test_pies_delete_error(mock_env: None, mock_client: MagicMock) -> None:
    mock_client.delete_pie.side_effect = Exception("API Error")
    result = runner.invoke(app, ["pies", "delete", "1"])
    assert result.exit_code == 0


def test_pies_create_json(mock_env: None, mock_client: MagicMock) -> None:
    mock_model = MagicMock()
    mock_model.model_dump_json.return_value = '{"id": 1}'
    mock_client.create_pie.return_value = mock_model

    payload = '{"dividendCashAction": "REINVEST", "icon": "Default", "name": "P1"}'
    result = runner.invoke(app, ["pies", "create", payload])
    assert result.exit_code == 0


def test_pies_create_file(
    mock_env: None, mock_client: MagicMock, tmp_path: Any
) -> None:
    mock_model = MagicMock()
    mock_model.model_dump_json.return_value = '{"id": 1}'
    mock_client.create_pie.return_value = mock_model

    payload_file = tmp_path / "payload.json"
    payload_file.write_text(
        '{"dividendCashAction": "REINVEST", "icon": "Default", "name": "P1"}'
    )

    result = runner.invoke(app, ["pies", "create", str(payload_file)])
    assert result.exit_code == 0


def test_pies_create_error(mock_env: None, mock_client: MagicMock) -> None:
    mock_client.create_pie.side_effect = Exception("API Error")
    payload = '{"dividendCashAction": "REINVEST", "icon": "Default", "name": "P1"}'
    result = runner.invoke(app, ["pies", "create", payload])
    assert result.exit_code == 0


def test_pies_update_json(mock_env: None, mock_client: MagicMock) -> None:
    mock_model = MagicMock()
    mock_model.model_dump_json.return_value = '{"id": 1}'
    mock_client.update_pie.return_value = mock_model

    payload = '{"dividendCashAction": "REINVEST", "icon": "Default", "name": "P1"}'
    result = runner.invoke(app, ["pies", "update", "1", payload])
    assert result.exit_code == 0


def test_pies_update_file(
    mock_env: None, mock_client: MagicMock, tmp_path: Any
) -> None:
    mock_model = MagicMock()
    mock_model.model_dump_json.return_value = '{"id": 1}'
    mock_client.update_pie.return_value = mock_model

    payload_file = tmp_path / "payload.json"
    payload_file.write_text(
        '{"dividendCashAction": "REINVEST", "icon": "Default", "name": "P1"}'
    )

    result = runner.invoke(app, ["pies", "update", "1", str(payload_file)])
    assert result.exit_code == 0


def test_pies_update_error(mock_env: None, mock_client: MagicMock) -> None:
    mock_client.update_pie.side_effect = Exception("API Error")
    payload = '{"dividendCashAction": "REINVEST", "icon": "Default", "name": "P1"}'
    result = runner.invoke(app, ["pies", "update", "1", payload])
    assert result.exit_code == 0


def test_pies_duplicate_json(mock_env: None, mock_client: MagicMock) -> None:
    mock_model = MagicMock()
    mock_model.model_dump_json.return_value = '{"id": 1}'
    mock_client.duplicate_pie.return_value = mock_model

    payload = '{"icon": "Default", "name": "P1"}'
    result = runner.invoke(app, ["pies", "duplicate", "1", payload])
    assert result.exit_code == 0


def test_pies_duplicate_file(
    mock_env: None, mock_client: MagicMock, tmp_path: Any
) -> None:
    mock_model = MagicMock()
    mock_model.model_dump_json.return_value = '{"id": 1}'
    mock_client.duplicate_pie.return_value = mock_model

    payload_file = tmp_path / "payload.json"
    payload_file.write_text('{"icon": "Default", "name": "P1"}')

    result = runner.invoke(app, ["pies", "duplicate", "1", str(payload_file)])
    assert result.exit_code == 0


def test_pies_duplicate_error(mock_env: None, mock_client: MagicMock) -> None:
    mock_client.duplicate_pie.side_effect = Exception("API Error")
    payload = '{"icon": "Default", "name": "P1"}'
    result = runner.invoke(app, ["pies", "duplicate", "1", payload])
    assert result.exit_code == 0


def test_pies_components(mock_env: None, mock_client: MagicMock) -> None:
    mock_detail = MagicMock()
    mock_instrument = MagicMock()
    mock_instrument.model_dump.return_value = {"ticker": "AAPL_US_EQ"}
    mock_detail.instruments = [mock_instrument]
    mock_client.get_pie_by_id.return_value = mock_detail

    result = runner.invoke(app, ["pies", "components", "1"])
    assert result.exit_code == 0
    assert "AAPL" in result.stdout


def test_pies_components_empty(mock_env: None, mock_client: MagicMock) -> None:
    mock_detail = MagicMock()
    mock_detail.instruments = []
    mock_client.get_pie_by_id.return_value = mock_detail

    result = runner.invoke(app, ["pies", "components", "1"])
    assert result.exit_code == 0
    assert "no components" in result.stdout


def test_pies_components_error(mock_env: None, mock_client: MagicMock) -> None:
    mock_client.get_pie_by_id.side_effect = Exception("API Error")
    result = runner.invoke(app, ["pies", "components", "1"])
    assert result.exit_code == 0
    assert "Error" in result.stdout
