"""Tests for the wallet's PNL and trading behavior on the lookup page (#129).

docs/specs/dashboard.md FR-14 (realized, unrealized and total PNL) and FR-15
(win rate, average entry price, market categories traded and holding period,
with the counts of open and incomplete positions), shown empty, never zero,
when there is nothing to compute (#129 step 1, trader-ranking FR-18).

Expected values for wallet W are the ranking spec's "Metrics for wallet W"
(docs/specs/trader-ranking.md): win rate 50%, average entry price 0.3429,
Politics 58.3% of spend with PNL 44.00 and Crypto 41.7% with -50.00, primary
Politics, holding period mean and median 35 days. With M1 unresolved at
T = 2026-02-25: win rate 0%, holding period 20 days, 1 open position aged 46 days.
"""
from dataclasses import replace  # relabel wallets
from datetime import datetime, timedelta, timezone  # times for hand built trades
from decimal import Decimal  # exact numbers

import pytest  # fixtures and expected errors
from fastapi.testclient import TestClient  # requests the pages without a server

from app.demo_data import (
    demo_address, demo_as_of, demo_behavior, demo_market_categories, demo_positions, spec_config,
    spec_example_wallets,
)
from app.leaderboard import create_app, format_days, format_price
from services.entry_categories import compute_entry_and_categories
from services.leaderboard_results import build_leaderboard_results
from services.positions import Trade, build_positions
from services.realized_pnl import compute_realized_pnl
from services.resolutions import set_status
from services.trading_metrics import compute_trading_metrics
from services.unrealized_pnl import compute_unrealized_pnl
from services.wallet_behavior import build_wallet_behavior

W = demo_address["W"]


def client_with(positions=None, behavior=None):
    """The dashboard on the spec's five wallets, with the given stored positions and behavior."""
    results = build_leaderboard_results(
        spec_example_wallets(), spec_config, demo_as_of, "all", None, positions, behavior
    )
    return TestClient(create_app({"all": results}))


def behavior_from(trades, resolutions, as_of, prices, categories=None):
    """Run the metric steps ahead of time, as the pipeline would, and return the behavior records."""
    positions = build_positions(trades, as_of=as_of)
    statuses = set_status(positions, resolutions, as_of)
    realized = compute_realized_pnl(positions, statuses)
    unrealized = compute_unrealized_pnl(positions, statuses, prices)
    return build_wallet_behavior(
        compute_trading_metrics(positions, statuses, realized, as_of),
        compute_entry_and_categories(positions, realized, unrealized, categories or {}),
    )


def figure(html: str, label: str) -> str:
    """Return the value cell next to a row heading."""
    start = html.index(f'<th scope="row">{label}</th><td>') + len(f'<th scope="row">{label}</th><td>')
    return html[start:html.index("</td>", start)]


def category_rows(html: str) -> list[list[str]]:
    """Return the market categories table as rows of cell text."""
    import re

    table = html[html.index('aria-label="Market categories traded"'):]
    table = table[:table.index("</table>")]
    return [
        [re.sub(r"<[^>]+>", "", c).strip() for c in re.findall(r"<td[^>]*>(.*?)</td>", row, re.S)]
        for row in re.findall(r"<tr>(.*?)</tr>", table, re.S)[1:]  # skip the heading row
    ]


@pytest.fixture
def w_page():
    """W's lookup page in the demo: positions and behavior from the worked example, M1 resolved."""
    return client_with(demo_positions(), demo_behavior()).get(f"/wallet/{W}").text


# --- FR-14: realized, unrealized and total PNL ---


def test_wallet_page_shows_realized_unrealized_and_total_pnl(w_page):
    """FR-14: W with M1 resolved: realized -6.00, unrealized 0.00, total -6.00 (position spec wallet totals)."""
    assert figure(w_page, "Realized PNL (USD)") == "-6.00"
    assert figure(w_page, "Unrealized PNL (USD)") == "0.00"
    assert figure(w_page, "Total PNL (USD)") == "-6.00"


# --- FR-15: the behavior metrics, against the ranking spec's "Metrics for wallet W" ---


def test_win_rate_is_one_of_two(w_page):
    assert figure(w_page, "Win rate") == "50.00%"


def test_average_entry_price_is_0_3429(w_page):
    """120.00 / 350 shares = 0.342857..., shown as 0.3429."""
    assert figure(w_page, "Average entry price") == "0.3429"


def test_holding_period_mean_and_median_are_35_days(w_page):
    assert figure(w_page, "Holding period, mean") == "35.0 days"
    assert figure(w_page, "Holding period, median") == "35.0 days"


def test_holding_period_median_differs_from_mean():
    """Three positions sold out after 2, 4 and 30 days: mean 12.0, median 4.0 (trader-ranking FR-16)."""
    day0 = datetime(2026, 1, 1, tzinfo=timezone.utc)
    trades = []
    for block, (market, days) in enumerate((("M1", 2), ("M2", 4), ("M3", 30))):
        trades.append(Trade(W, market, f"{market}_YES", "buy", Decimal("1"), Decimal("0.50"), 2 * block + 1, 0, day0))
        trades.append(Trade(W, market, f"{market}_YES", "sell", Decimal("1"), Decimal("0.60"), 2 * block + 2, 0, day0 + timedelta(days=days)))
    html = client_with(None, behavior_from(trades, [], demo_as_of, {})).get(f"/wallet/{W}").text
    assert figure(html, "Holding period, mean") == "12.0 days"
    assert figure(html, "Holding period, median") == "4.0 days"


def test_open_and_incomplete_position_counts(w_page):
    assert figure(w_page, "Open positions") == "0"
    assert figure(w_page, "Incomplete positions") == "0"


def test_market_categories_with_share_pnl_and_primary(w_page):
    """Politics 70 / 120 = 58.33% with 44.00, Crypto 50 / 120 = 41.67% with -50.00; primary Politics."""
    assert category_rows(w_page) == [
        ["Crypto", "41.67%", "-50.00"],
        ["Politics (primary)", "58.33%", "44.00"],
    ]
    assert figure(w_page, "Primary category") == "Politics"


def test_open_position_changes_the_metrics_as_the_spec_says(
    worked_example_trades, worked_example_resolutions, worked_example_latest_prices
):
    """M1 unresolved at T = 2026-02-25: win rate 0% (a real zero), holding 20 days, 1 open, A aged 46 days."""
    trades = [replace(t, wallet=W) for t in worked_example_trades]
    as_of = datetime(2026, 2, 25, tzinfo=timezone.utc)
    behavior = behavior_from(trades, worked_example_resolutions, as_of, worked_example_latest_prices, demo_market_categories)
    html = client_with(None, behavior).get(f"/wallet/{W}").text
    assert figure(html, "Win rate") == "0.00%"  # B lost: 0 of 1, not empty
    assert figure(html, "Holding period, mean") == "20.0 days"
    assert figure(html, "Open positions") == "1"
    assert "M1_YES 46.0 days" in html  # FR-17: age at T, apart from the holding period
    assert figure(html, "Average entry price") == "0.3429"  # buys only, unchanged (FR-14)


def test_market_without_a_category_is_uncategorized():
    when = datetime(2026, 1, 1, tzinfo=timezone.utc)
    trades = [Trade(W, "M7", "M7_YES", "buy", Decimal("10"), Decimal("0.50"), 1, 0, when)]
    html = client_with(None, behavior_from(trades, [], demo_as_of, {"M7_YES": Decimal("0.50")})).get(f"/wallet/{W}").text
    assert category_rows(html) == [["Uncategorized (primary)", "100.00%", "0.00"]]


# --- #129 step 1 and trader-ranking FR-18: empty, never zero ---


def test_only_an_open_position_leaves_win_rate_and_holding_period_empty():
    when = datetime(2026, 1, 1, tzinfo=timezone.utc)
    trades = [Trade(W, "M7", "M7_YES", "buy", Decimal("10"), Decimal("0.50"), 1, 0, when)]
    html = client_with(None, behavior_from(trades, [], demo_as_of, {"M7_YES": Decimal("0.60")})).get(f"/wallet/{W}").text
    assert figure(html, "Win rate") == "—"
    assert figure(html, "Holding period, mean") == "—"
    assert figure(html, "Holding period, median") == "—"
    assert figure(html, "Average entry price") == "0.5000"  # it has a buy, so this one is a number


def test_only_an_unmatched_sell_leaves_entry_price_and_primary_category_empty():
    """A wallet with no buys has nothing to divide: average entry price, share and primary are empty."""
    when = datetime(2026, 1, 1, tzinfo=timezone.utc)
    trades = [Trade(W, "M8", "M8_YES", "sell", Decimal("5"), Decimal("0.70"), 1, 0, when)]
    html = client_with(None, behavior_from(trades, [], demo_as_of, {}, {"M8": "Sports"})).get(f"/wallet/{W}").text
    assert figure(html, "Average entry price") == "—"
    assert figure(html, "Primary category") == "—"
    assert figure(html, "Win rate") == "—"
    assert figure(html, "Incomplete positions") == "1"
    assert category_rows(html)[0][:2] == ["Sports", "—"]


def test_wallet_without_stored_behavior_says_so_and_keeps_its_stored_win_rate():
    results = build_leaderboard_results(
        spec_example_wallets(), spec_config, demo_as_of, "all", {demo_address["Y"]: Decimal("0.6")}
    )
    html = TestClient(create_app({"all": results})).get(f"/wallet/{demo_address['Y']}").text
    assert "No trading behavior is stored for this wallet yet." in html
    assert figure(html, "Win rate") == "60.00%"


@pytest.mark.parametrize("value, expected", [(Decimal("0.342857"), "0.3429"), (Decimal("0.5"), "0.5000"), (None, "—")])
def test_prices_show_four_decimals_and_empty_stays_empty(value, expected):
    assert format_price(value) == expected


@pytest.mark.parametrize("value, expected", [(Decimal("35"), "35.0 days"), (Decimal("1.25"), "1.3 days"), (None, "—")])
def test_days_show_one_decimal_and_empty_stays_empty(value, expected):
    assert format_days(value) == expected


# --- the joining step and NFR-2 ---


def test_behavior_needs_both_metric_sets_for_the_same_wallets():
    with pytest.raises(ValueError, match="cover different wallets"):
        build_wallet_behavior({"0xa": object()}, {})


def test_behavior_values_equal_the_metric_modules_output(
    worked_example_trades, worked_example_resolutions, worked_example_latest_prices
):
    """NFR-3 of the dashboard spec: a figure on the page equals what the calculation produced."""
    positions = build_positions(worked_example_trades, as_of=demo_as_of)
    statuses = set_status(positions, worked_example_resolutions, demo_as_of)
    realized = compute_realized_pnl(positions, statuses)
    unrealized = compute_unrealized_pnl(positions, statuses, worked_example_latest_prices)
    trading = compute_trading_metrics(positions, statuses, realized, demo_as_of)
    entry = compute_entry_and_categories(positions, realized, unrealized, demo_market_categories)
    behavior = build_wallet_behavior(trading, entry)
    for wallet, record in behavior.items():
        assert record.win_rate == trading[wallet].win_rate
        assert record.mean_holding_days == trading[wallet].mean_holding_days
        assert record.average_entry_price == entry[wallet].average_entry_price
        assert record.categories == entry[wallet].categories


def test_lookup_page_does_not_recompute_behavior(monkeypatch):
    client = client_with(demo_positions(), demo_behavior())  # computed here, once

    def must_not_run(*args, **kwargs):
        raise AssertionError("a page request must not recompute")

    import services.entry_categories as entry_categories
    import services.trading_metrics as trading_metrics
    import services.wallet_behavior as wallet_behavior
    monkeypatch.setattr(trading_metrics, "compute_trading_metrics", must_not_run)
    monkeypatch.setattr(entry_categories, "compute_entry_and_categories", must_not_run)
    monkeypatch.setattr(wallet_behavior, "build_wallet_behavior", must_not_run)
    assert client.get(f"/wallet/{W}").status_code == 200
