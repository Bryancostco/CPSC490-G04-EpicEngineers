
from unittest.mock import MagicMock, patch

from fastapi.testclient import TestClient

from main import app


client = TestClient(app)


@patch("app.routes.rankings.load_settings")
@patch("app.routes.rankings.snowflake_connection")
@patch("app.routes.rankings.get_all_rankings")
def test_get_pnl_rankings(
    mock_rankings,
    mock_connection,
    mock_settings,
):
    mock_settings.return_value = MagicMock()

    mock_connection.return_value.__enter__ = MagicMock()
    mock_connection.return_value.__exit__ = MagicMock(return_value=False)

    mock_rankings.return_value = [
        (
            "snapshot-123",
            "wallet-abc",
            1,
            150.50,
            100.00,
            0.505,
            None,
            120.00,
            30.50,
        )
    ]

    response = client.get("/rankings/pnl")

    assert response.status_code == 200

    data = response.json()

    assert data["count"] == 1
    assert data["rankings"][0]["wallet"] == "wallet-abc"
    assert data["rankings"][0]["rank"] == 1
    assert data["rankings"][0]["total_pnl"] == 150.50


@patch("app.routes.wallets.load_settings")
@patch("app.routes.wallets.snowflake_connection")
@patch("app.routes.wallets.get_wallet_summary")
def test_get_wallet_summary(
    mock_summary,
    mock_connection,
    mock_settings,
):
    mock_settings.return_value = MagicMock()

    mock_connection.return_value.__enter__ = MagicMock()
    mock_connection.return_value.__exit__ = MagicMock(return_value=False)

    mock_summary.return_value = (
        "wallet-abc",
        10,
        4,
        6,
        100.0,
        50.0,
        150.0,
        500.0,
        300.0,
        0,
    )

    response = client.get("/wallets/wallet-abc")

    assert response.status_code == 200

    data = response.json()

    assert data["wallet"] == "wallet-abc"
    assert data["total_positions"] == 10
    assert data["open_positions"] == 4
    assert data["closed_positions"] == 6
    assert data["total_pnl"] == 150.0


@patch("app.routes.wallets.load_settings")
@patch("app.routes.wallets.snowflake_connection")
@patch("app.routes.wallets.get_wallet_summary")
def test_wallet_not_found(
    mock_summary,
    mock_connection,
    mock_settings,
):
    mock_settings.return_value = MagicMock()

    mock_connection.return_value.__enter__ = MagicMock()
    mock_connection.return_value.__exit__ = MagicMock(return_value=False)

    mock_summary.return_value = None

    response = client.get("/wallets/unknown-wallet")

    assert response.status_code == 404
    assert response.json() == {
        "detail": "Wallet not found."
    }


@patch("app.routes.rankings.load_settings")
@patch("app.routes.rankings.snowflake_connection")
@patch("app.routes.rankings.get_all_rankings")
def test_empty_pnl_rankings(
    mock_rankings,
    mock_connection,
    mock_settings,
):
    mock_settings.return_value = MagicMock()

    mock_connection.return_value.__enter__ = MagicMock()
    mock_connection.return_value.__exit__ = MagicMock(return_value=False)

    mock_rankings.return_value = []

    response = client.get("/rankings/pnl")

    assert response.status_code == 200
    assert response.json() == {
        "count": 0,
        "rankings": [],
    }


@patch("app.routes.rankings.load_settings")
@patch("app.routes.rankings.snowflake_connection")
@patch("app.routes.rankings.get_all_rankings")
def test_pnl_rankings_database_error(
    mock_rankings,
    mock_connection,
    mock_settings,
):
    mock_settings.return_value = MagicMock()

    mock_connection.return_value.__enter__ = MagicMock()
    mock_connection.return_value.__exit__ = MagicMock(return_value=False)

    mock_rankings.side_effect = Exception(
        "Database connection failed"
    )

    response = client.get("/rankings/pnl")

    assert response.status_code == 500
    assert response.json() == {
        "detail": "Unable to retrieve PNL rankings."
    }
