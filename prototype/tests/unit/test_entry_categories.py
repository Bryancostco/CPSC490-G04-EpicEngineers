"""Tests for #119: average entry price and market categories, FR-14 and FR-15 of docs/specs/trader-ranking.md.

Every expected number for wallet W comes from the spec's "Metrics for wallet W"
worked example. The categories (M1 Politics, M2 Crypto) are fixture values
until open question Q3 (#115) says where a market's category lives. Each test
is written so it fails if its requirement is removed from the code.
"""
from datetime import datetime, timezone  # times for hand built cases
from decimal import ROUND_HALF_UP, Decimal  # exact numbers (NFR-2) and display rounding

from services.entry_categories import compute_entry_and_categories  # the code under test
from services.positions import Trade, build_positions  # positions from #108
from services.realized_pnl import compute_realized_pnl  # realized PNL from #110
from services.resolutions import set_status  # statuses from #109
from services.unrealized_pnl import compute_unrealized_pnl  # unrealized PNL from #111

# The spec's made up proxy wallet W and its positions.
wallet_w = "0xwallet_w"  # wallet W
position_a = (wallet_w, "M1", "M1_YES")  # W holds YES in M1
position_b = (wallet_w, "M2", "M2_NO")  # W holds NO in M2

# Times for hand built cases.
some_time = datetime(2026, 1, 1, tzinfo=timezone.utc)  # every hand built trade
later = datetime(2026, 6, 1, tzinfo=timezone.utc)  # an as of time after them


def metrics_at(trades, resolutions, as_of, latest_prices, market_categories):
    """Run steps 2 to 5 at T and return average entry price and categories per wallet."""
    positions = build_positions(trades, as_of=as_of)  # step 2 at T
    statuses = set_status(positions, resolutions, as_of)  # step 3 at T
    realized = compute_realized_pnl(positions, statuses)  # step 4, realized (#110)
    unrealized = compute_unrealized_pnl(positions, statuses, latest_prices)  # step 4, unrealized (#111)
    return compute_entry_and_categories(positions, realized, unrealized, market_categories)  # step 5, this task


def trade(market: str, side: str, shares: str, price: str, block: int, wallet: str = "0xw") -> Trade:
    """Return a fill of the market's YES token."""
    return Trade(wallet, market, f"{market}_YES", side, Decimal(shares), Decimal(price), block, 0, some_time)  # one fill


def by_category(w):
    """Return a wallet's category rows keyed by label."""
    return {row.category: row for row in w.categories}  # label to row


def worked_w(fixture_trades, fixture_resolutions, fixture_as_of, fixture_prices, fixture_categories, case):
    """Return wallet W's metrics for one of the worked example's two as of times."""
    return metrics_at(fixture_trades, fixture_resolutions, fixture_as_of[case], fixture_prices, fixture_categories)[wallet_w]  # W


# --- FR-14: average entry price ----------------------------------------------


def test_fr14_average_entry_price_is_120_over_350(
    worked_example_trades, worked_example_resolutions, worked_example_as_of,
    worked_example_latest_prices, worked_example_market_categories,
):
    """FR-14: (100 × 0.40 + 50 × 0.60 + 200 × 0.25) ÷ (100 + 50 + 200) = 120 ÷ 350, which displays as 0.3429 (spec table)."""
    w = worked_w(worked_example_trades, worked_example_resolutions, worked_example_as_of,
                 worked_example_latest_prices, worked_example_market_categories, "m1_resolved")  # T after M1
    assert (w.amount_spent, w.shares_bought) == (Decimal("120.00"), Decimal("350"))  # the two sums
    assert w.average_entry_price == Decimal("120") / Decimal("350")  # exact ratio, not rounded early (NFR-2)
    assert w.average_entry_price.quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP) == Decimal("0.3429")  # spec's display value


def test_fr14_ignores_sells_so_it_is_unchanged_when_m1_is_open(
    worked_example_trades, worked_example_resolutions, worked_example_as_of,
    worked_example_latest_prices, worked_example_market_categories,
):
    """FR-14: buys only, so with M1 unresolved the average entry price stays 0.3429 (spec table); the 120 @ 0.70 sale is ignored."""
    w = worked_w(worked_example_trades, worked_example_resolutions, worked_example_as_of,
                 worked_example_latest_prices, worked_example_market_categories, "m1_unresolved")  # T before M1
    assert w.average_entry_price == Decimal("120") / Decimal("350")  # counting the sale would give 204 ÷ 470


def test_fr14_weights_by_shares_not_by_trade():
    """FR-14: 90 shares @ 0.10 and 10 @ 0.90 give 18 ÷ 100 = 0.18, not the per trade mean 0.50."""
    trades = [trade("M1", "buy", "90", "0.10", 1), trade("M1", "buy", "10", "0.90", 2)]  # two buys
    w = metrics_at(trades, [], later, {"M1_YES": Decimal("0.50")}, {"M1": "Sports"})["0xw"]  # open at T
    assert w.average_entry_price == Decimal("0.18")  # share weighted


def test_fr14_no_buys_gives_an_empty_average_entry_price():
    """FR-14 with FR-18: a wallet that only sold (shares bought before the window) has nothing to divide, so it is empty, not zero."""
    trades = [trade("M1", "sell", "10", "0.70", 1)]  # incomplete under FR-5
    w = metrics_at(trades, [], later, {}, {"M1": "Sports"})["0xw"]  # closed: no shares held
    assert w.shares_bought == Decimal("0")  # no buys
    assert w.average_entry_price is None  # empty, never zero


# --- FR-15: market categories -------------------------------------------------


def test_fr15_categories_with_m1_resolved(
    worked_example_trades, worked_example_resolutions, worked_example_as_of,
    worked_example_latest_prices, worked_example_market_categories,
):
    """FR-15: Politics 70 ÷ 120 = 58.3% with PNL 44.00, Crypto 50 ÷ 120 = 41.7% with PNL −50.00, primary Politics (spec table)."""
    w = worked_w(worked_example_trades, worked_example_resolutions, worked_example_as_of,
                 worked_example_latest_prices, worked_example_market_categories, "m1_resolved")  # T after M1
    rows = by_category(w)  # label to row
    assert sorted(rows) == ["Crypto", "Politics"]  # each category traded
    assert rows["Politics"].share_of_amount_spent == Decimal("70") / Decimal("120")  # 58.3%
    assert rows["Crypto"].share_of_amount_spent == Decimal("50") / Decimal("120")  # 41.7%
    assert rows["Politics"].share_of_amount_spent.quantize(Decimal("0.001"), rounding=ROUND_HALF_UP) == Decimal("0.583")  # display
    assert rows["Crypto"].share_of_amount_spent.quantize(Decimal("0.001"), rounding=ROUND_HALF_UP) == Decimal("0.417")  # display
    assert (rows["Politics"].total_pnl, rows["Crypto"].total_pnl) == (Decimal("44.00"), Decimal("-50.00"))  # PNL by category
    assert w.primary_category == "Politics"  # largest share of amount spent
    assert rows["Politics"].positions == (position_a,)  # traced to A (NFR-3)


def test_fr15_category_pnl_includes_unrealized_when_m1_is_open(
    worked_example_trades, worked_example_resolutions, worked_example_as_of,
    worked_example_latest_prices, worked_example_market_categories,
):
    """FR-15: total PNL in a category is realized plus unrealized: Politics = 32.00 − 1.50 = 30.50 with M1 open."""
    w = worked_w(worked_example_trades, worked_example_resolutions, worked_example_as_of,
                 worked_example_latest_prices, worked_example_market_categories, "m1_unresolved")  # T before M1
    rows = by_category(w)  # label to row
    assert rows["Politics"].total_pnl == Decimal("30.50")  # realized 32.00 + unrealized −1.50
    assert rows["Crypto"].total_pnl == Decimal("-50.00")  # B is closed either way
    assert sum((row.total_pnl for row in w.categories), Decimal("0")) == Decimal("-19.50")  # matches the wallet total


def test_fr15_market_without_a_category_is_uncategorized():
    """FR-15: a market with no category is reported as Uncategorized."""
    trades = [trade("M1", "buy", "10", "0.40", 1), trade("M9", "buy", "30", "0.50", 2)]  # M9 has no category
    w = metrics_at(trades, [], later, {"M1_YES": Decimal("0.40"), "M9_YES": Decimal("0.50")}, {"M1": "Sports"})["0xw"]  # both open
    rows = by_category(w)  # label to row
    assert sorted(rows) == ["Sports", "Uncategorized"]  # M9 is labelled, not dropped
    assert rows["Uncategorized"].amount_spent == Decimal("15.00")  # 30 × 0.50
    assert w.primary_category == "Uncategorized"  # 15.00 beats 4.00


def test_fr15_primary_category_is_by_amount_spent_not_by_shares_or_pnl():
    """FR-15: primary is the largest share of amount spent: Crypto spends 9.00 on 10 shares, Sports 5.00 on 50 shares."""
    trades = [trade("M1", "buy", "50", "0.10", 1), trade("M2", "buy", "10", "0.90", 2)]  # Sports more shares, Crypto more spend
    w = metrics_at(trades, [], later, {"M1_YES": Decimal("0.90"), "M2_YES": Decimal("0.10")}, {"M1": "Sports", "M2": "Crypto"})["0xw"]  # open
    rows = by_category(w)  # label to row
    assert rows["Sports"].total_pnl > rows["Crypto"].total_pnl  # Sports has the better PNL
    assert w.primary_category == "Crypto"  # but Crypto has the larger amount spent


def test_fr15_two_markets_in_one_category_are_summed():
    """FR-15 reports each category once: two Sports markets add up to one row."""
    trades = [trade("M1", "buy", "10", "0.40", 1), trade("M2", "buy", "10", "0.60", 2)]  # both Sports
    w = metrics_at(trades, [], later, {"M1_YES": Decimal("0.50"), "M2_YES": Decimal("0.50")}, {"M1": "Sports", "M2": "Sports"})["0xw"]  # open
    assert [(row.category, row.amount_spent, row.share_of_amount_spent) for row in w.categories] == [
        ("Sports", Decimal("10.00"), Decimal("1"))  # one row, all of the spend
    ]  # end of the rows


def test_fr15_no_buys_gives_an_empty_share_and_no_primary_category():
    """FR-15 with FR-18: with nothing spent there is nothing to divide, so shares and the primary category are empty."""
    trades = [trade("M1", "sell", "10", "0.70", 1)]  # incomplete under FR-5
    w = metrics_at(trades, [], later, {}, {"M1": "Sports"})["0xw"]  # closed: no shares held
    assert by_category(w)["Sports"].share_of_amount_spent is None  # empty, never zero
    assert w.primary_category is None  # empty
