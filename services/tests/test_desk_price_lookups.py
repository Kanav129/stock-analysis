"""Price lookups used by the desk must not scan the full intraday ladder."""
from datetime import datetime
from unittest.mock import MagicMock, patch

from services.holdings_service import HoldingsService
from services.watchlist_service import WatchlistService


def assert_postgres_query_text(sql: str) -> None:
    """Postgres does not treat '#' as a comment, so a Python pragma in the string is a syntax error."""
    assert "#" not in sql
    assert "--" not in sql
    assert "/*" not in sql
    assert "pragma" not in sql.lower()


@patch("services.holdings_service.get_db_client")
def test_latest_closes_uses_recent_window_then_daily_fallback(mock_get_db):
    db = MagicMock()
    db.fetch_query.side_effect = [
        ([("AAPL", 11.0, datetime(2026, 8, 1))], None),
        ([("MSFT", 9.0, datetime(2026, 7, 1))], None),
    ]
    mock_get_db.return_value = db

    out = HoldingsService()._latest_closes(["AAPL", "MSFT"])

    assert out["AAPL"]["close"] == 11.0
    assert out["MSFT"]["close"] == 9.0
    assert "2026-07-01" in out["MSFT"]["date"]
    first_sql = db.fetch_query.call_args_list[0].args[0]
    second_sql = db.fetch_query.call_args_list[1].args[0]
    assert "INTERVAL '7 days'" in first_sql
    assert "bar_interval = '1d'" in second_sql
    assert_postgres_query_text(first_sql)
    assert_postgres_query_text(second_sql)
    assert db.fetch_query.call_args_list[1].args[1] == (("MSFT",),)


@patch("services.holdings_service.get_db_client")
def test_latest_closes_skips_fallback_when_every_ticker_is_recent(mock_get_db):
    db = MagicMock()
    db.fetch_query.return_value = ([("AAPL", 11.0, datetime(2026, 8, 1))], None)
    mock_get_db.return_value = db

    out = HoldingsService()._latest_closes(["AAPL"])

    assert out["AAPL"]["close"] == 11.0
    assert db.fetch_query.call_count == 1


@patch("services.holdings_service.get_db_client")
def test_prior_daily_closes_bounds_the_window(mock_get_db):
    db = MagicMock()
    db.fetch_query.return_value = ([], None)
    mock_get_db.return_value = db

    assert HoldingsService()._prior_daily_closes(["AAPL"]) == {}

    sql = db.fetch_query.call_args.args[0]
    assert "bar_interval = '1d'" in sql
    assert "INTERVAL '40 days'" in sql
    assert_postgres_query_text(sql)


@patch.object(HoldingsService, "_latest_snapshot_time", return_value=None)
@patch.object(
    HoldingsService,
    "sync_metadata",
    return_value={"holdings_synced_at": None, "source": "ibkr_flex"},
)
@patch.object(HoldingsService, "_prior_daily_closes", return_value={"AAPL": 10.0})
@patch.object(HoldingsService, "get_current_holdings")
def test_portfolio_summary_reuses_loaded_holdings(mock_load, _prior, _meta, _snap):
    summary = HoldingsService().portfolio_summary(
        [
            {
                "ticker": "AAPL",
                "quantity": 2,
                "avg_cost": 10,
                "market_value": 30,
                "unrealized_pnl": 10,
                "market_price": 15,
                "price_date": "2026-08-01",
            }
        ]
    )

    mock_load.assert_not_called()
    assert summary["total_value"] == 30
    assert summary["total_unrealized_pnl"] == 10
    assert summary["position_count"] == 1
    assert summary["day_change_pct"] == 50.0


@patch("services.watchlist_service.RatingsService")
@patch("services.watchlist_service.get_db_client")
def test_watchlist_enrichment_scopes_ratings_and_bounds_prices(mock_get_db, mock_ratings_cls):
    added = datetime(2026, 1, 2)
    db = MagicMock()
    db.fetch_query.side_effect = [
        ([(1, "aapl", "note", added)], ["id", "ticker", "notes", "added_at"]),
        ([("aapl", 12.5, added)], ["ticker", "close", "date"]),
    ]
    mock_get_db.return_value = db
    ratings = MagicMock()
    ratings.get_latest_ratings.return_value = [
        {
            "ticker": "AAPL",
            "rating": "BUY",
            "score": 3,
            "reasoning": "because the trend is intact and volume confirms it",
            "report_type": "core",
        }
    ]
    mock_ratings_cls.return_value = ratings

    items = WatchlistService().list_items()

    ratings.get_latest_ratings.assert_called_once_with(["aapl"])
    price_sql = db.fetch_query.call_args_list[1].args[0]
    assert "INTERVAL '7 days'" in price_sql
    assert_postgres_query_text(price_sql)
    assert db.fetch_query.call_count == 2
    assert items[0]["rating"] == "BUY"
    assert items[0]["latest_price"] == 12.5
    assert items[0]["description"]


@patch("services.watchlist_service.get_db_client")
def test_watchlist_price_fallback_sql_has_no_comment(mock_get_db):
    added = datetime(2026, 1, 2)
    db = MagicMock()
    db.fetch_query.side_effect = [
        ([], ["ticker", "close", "date"]),
        ([("MSFT", 9.0, added)], ["ticker", "close", "date"]),
    ]
    mock_get_db.return_value = db

    out = WatchlistService._latest_prices(["MSFT"])

    assert out["MSFT"]["close"] == 9.0
    recent_sql = db.fetch_query.call_args_list[0].args[0]
    fallback_sql = db.fetch_query.call_args_list[1].args[0]
    assert "INTERVAL '7 days'" in recent_sql
    assert "bar_interval = '1d'" in fallback_sql
    assert_postgres_query_text(recent_sql)
    assert_postgres_query_text(fallback_sql)
    assert db.fetch_query.call_args_list[1].args[1] == (["MSFT"],)


@patch("services.watchlist_service.RatingsService")
@patch("services.watchlist_service.get_db_client")
def test_watchlist_list_items_can_skip_enrichment(mock_get_db, mock_ratings_cls):
    db = MagicMock()
    db.fetch_query.return_value = (
        [(1, "AAPL", None, None)],
        ["id", "ticker", "notes", "added_at"],
    )
    mock_get_db.return_value = db

    items = WatchlistService().list_items(enrich=False)  # pragma: allowlist secret

    assert items == [{"id": 1, "ticker": "AAPL", "notes": None, "added_at": None}]
    assert db.fetch_query.call_count == 1
    mock_ratings_cls.assert_not_called()
