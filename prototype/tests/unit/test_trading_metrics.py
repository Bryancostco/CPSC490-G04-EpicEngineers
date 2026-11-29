"""Tests for #118: win rate, holding period and open position age, FR-12, FR-13 and FR-16 to FR-18 of docs/specs/trader-ranking.md.

Every expected number for wallet W comes from the spec's "Metrics for wallet W"
worked example, whose dates the shared fixture already uses (A's first buy
2026-01-10, M1 resolves 2026-03-01, B's buy 2026-02-01, M2 resolves
2026-02-21). Each test is written so it fails if its requirement is removed
from the code.
"""
from datetime import datetime, timedelta, timezone  # times for hand built cases
from decimal import Decimal  # exact numbers (NFR-2)

from services.positions import Trade, build_positions  # positions from #108
from services.realized_pnl import compute_realized_pnl  # realized PNL from #110
from services.resolutions import Resolution, set_status  # statuses from #109
from services.trading_metrics import compute_trading_metrics  # the code under test

# Keys of the worked example's two positions.
wallet_w = "0xwallet_w"  # the spec's made up proxy wallet W
position_a = (wallet_w, "M1", "M1_YES")  # W holds YES in M1
position_b = (wallet_w, "M2", "M2_NO")  # W holds NO in M2

# Times for hand built cases.
day0 = datetime(2026, 1, 1, tzinfo=timezone.utc)  # first buy in hand built cases
later = datetime(2026, 6, 1, tzinfo=timezone.utc)  # an as of time after every hand built trade


def day(n: int) -> datetime:
    """Return day0 plus n days."""
    return day0 + timedelta(days=n)  # a date n days in


def metrics_at(trades, resolutions, as_of):
    """Run steps 2 to 5 at T and return the trading metrics per wallet."""
    positions = build_positions(trades, as_of=as_of)  # step 2 at T
    statuses = set_status(positions, resolutions, as_of)  # step 3 at T
    realized = compute_realized_pnl(positions, statuses)  # step 4, realized half (#110)
    return compute_trading_metrics(positions, statuses, realized, as_of)  # step 5, this task


def buy(market: str, shares: str, price: str, block: int, when: datetime, wallet: str = "0xw") -> Trade:
    """Return a buy of the market's YES token."""
    return Trade(wallet, market, f"{market}_YES", "buy", Decimal(shares), Decimal(price), block, 0, when)  # one fill


def sell(market: str, shares: str, price: str, block: int, when: datetime, wallet: str = "0xw") -> Trade:
    """Return a sell of the market's YES token."""
    return Trade(wallet, market, f"{market}_YES", "sell", Decimal(shares), Decimal(price), block, 0, when)  # one fill


def resolves(market: str, when: datetime, yes: str = "1.00") -> Resolution:
    """Return a resolution of the market at the given time, with the YES payout given."""
    no = str(Decimal("1.00") - Decimal(yes))  # the other side
    return Resolution(market, when, {f"{market}_YES": Decimal(yes), f"{market}_NO": Decimal(no)})  # one record


# --- FR-12: win rate --------------------------------------------------------


def test_fr12_win_rate_with_m1_resolved_is_one_of_two(
    worked_example_trades, worked_example_resolutions, worked_example_as_of
):
    """FR-12: A wins (44.00 > 0), B loses (-50.00), so W's win rate is 1 / 2 = 50% (spec table)."""
    w = metrics_at(worked_example_trades, worked_example_resolutions, worked_example_as_of["m1_resolved"])[wallet_w]  # T after M1
    assert w.winning_positions == (position_a,)  # A wins
    assert w.counted_closed_positions == (position_a, position_b)  # both closed and complete
    assert w.win_rate == Decimal("0.5")  # 50%


def test_fr12_a_position_that_breaks_even_is_not_a_win():
    """FR-12: a winning position has realized PNL greater than zero, so break even counts as closed but not winning."""
    trades = [  # two closed positions: one gains, one breaks even
        buy("M1", "10", "0.40", 1, day(0)), sell("M1", "10", "0.50", 2, day(5)),  # +1.00
        buy("M2", "10", "0.40", 3, day(0)), sell("M2", "10", "0.40", 4, day(5)),  # 0.00
    ]  # end of trades
    w = metrics_at(trades, [], later)["0xw"]  # both sold out, so both closed (FR-9)
    assert w.win_rate == Decimal("0.5")  # 1 of 2


# --- FR-13: open and incomplete positions left out and counted ---------------


def test_fr13_open_position_leaves_the_win_rate_and_holding_period(
    worked_example_trades, worked_example_resolutions, worked_example_as_of
):
    """FR-13: with M1 unresolved, A is open, so only B counts: win rate 0 of 1, holding period 20 days, 1 open (spec table)."""
    w = metrics_at(worked_example_trades, worked_example_resolutions, worked_example_as_of["m1_unresolved"])[wallet_w]  # T before M1
    assert w.open_positions == (position_a,)  # A is open
    assert w.open_position_count == 1  # reported
    assert w.counted_closed_positions == (position_b,)  # only B counts
    assert w.win_rate == Decimal("0")  # 0%: B lost, and that is a real zero, not empty
    assert [p.key for p in w.holding_periods] == [position_b]  # A has no holding period
    assert (w.mean_holding_days, w.median_holding_days) == (Decimal("20"), Decimal("20"))  # spec: average 20, median 20


def test_fr13_incomplete_position_leaves_the_win_rate_and_holding_period():
    """FR-13: an incomplete closed position (sold more than its lots held) is counted apart, not in the win rate."""
    trades = [  # one complete loser, one incomplete "winner"
        buy("M1", "10", "0.50", 1, day(0)), sell("M1", "10", "0.40", 2, day(10)),  # complete, -1.00, 10 days
        buy("M2", "10", "0.40", 3, day(0)), sell("M2", "30", "0.90", 4, day(40)),  # incomplete: 20 shares unmatched, +5.00
    ]  # end of trades
    w = metrics_at(trades, [], later)["0xw"]  # both sold out, so both closed (FR-9)
    assert w.incomplete_positions == (("0xw", "M2", "M2_YES"),)  # M2 is incomplete under FR-5
    assert w.incomplete_position_count == 1  # reported
    assert w.counted_closed_positions == (("0xw", "M1", "M1_YES"),)  # only M1 counts
    assert w.win_rate == Decimal("0")  # counting M2 would give 1 / 2
    assert w.mean_holding_days == Decimal("10")  # counting M2 would give (10 + 40) / 2 = 25


# --- FR-16: holding period of closed positions ------------------------------


def test_fr16_holding_periods_with_m1_resolved_average_35_days(
    worked_example_trades, worked_example_resolutions, worked_example_as_of
):
    """FR-16: A 2026-01-10 to 2026-03-01 = 50 days, B 2026-02-01 to 2026-02-21 = 20 days; average 35, median 35 (spec table)."""
    w = metrics_at(worked_example_trades, worked_example_resolutions, worked_example_as_of["m1_resolved"])[wallet_w]  # T after M1
    assert [(p.key, p.days) for p in w.holding_periods] == [(position_a, Decimal("50")), (position_b, Decimal("20"))]  # per position
    assert w.mean_holding_days == Decimal("35")  # (50 + 20) / 2
    assert w.median_holding_days == Decimal("35")  # middle of two values


def test_fr16_sold_out_position_closes_at_the_zeroing_trade_not_a_later_resolution():
    """FR-16: lots taken to zero on day 12, market resolves on day 30: the close time is the zeroing trade, 12 days."""
    trades = [buy("M1", "10", "0.40", 1, day(0)), sell("M1", "4", "0.50", 2, day(5)), sell("M1", "6", "0.50", 3, day(12))]  # zero on day 12
    w = metrics_at(trades, [resolves("M1", day(30))], later)["0xw"]  # resolved, so closed by FR-8
    assert w.holding_periods[0].close_time == day(12)  # the trade that took the lots to zero
    assert w.holding_periods[0].days == Decimal("12")  # not 30


def test_fr16_resolution_first_closes_at_the_resolution_time():
    """FR-16: the market resolves on day 30 while shares are held, so the close time is the resolution, 30 days."""
    trades = [buy("M1", "10", "0.40", 1, day(0)), sell("M1", "4", "0.50", 2, day(5))]  # 6 shares still held
    w = metrics_at(trades, [resolves("M1", day(30))], later)["0xw"]  # resolved, so closed by FR-8
    assert w.holding_periods[0].close_time == day(30)  # the resolution time
    assert w.holding_periods[0].days == Decimal("30")  # resolution minus first buy


def test_fr16_median_differs_from_mean_with_an_odd_count():
    """FR-16 reports both the mean and the median: holding periods 2, 4 and 30 days give mean 12 and median 4."""
    trades = [  # three positions sold out after 2, 4 and 30 days
        buy("M1", "1", "0.50", 1, day(0)), sell("M1", "1", "0.60", 2, day(2)),  # 2 days
        buy("M2", "1", "0.50", 3, day(0)), sell("M2", "1", "0.60", 4, day(4)),  # 4 days
        buy("M3", "1", "0.50", 5, day(0)), sell("M3", "1", "0.60", 6, day(30)),  # 30 days
    ]  # end of trades
    w = metrics_at(trades, [], later)["0xw"]  # all closed (FR-9)
    assert w.mean_holding_days == Decimal("12")  # (2 + 4 + 30) / 3
    assert w.median_holding_days == Decimal("4")  # the middle value


# --- FR-17: age of open positions -------------------------------------------


def test_fr17_open_position_age_is_t_minus_first_buy(
    worked_example_trades, worked_example_resolutions, worked_example_as_of
):
    """FR-17: with M1 unresolved at T = 2026-02-25, A's age is 2026-02-25 - 2026-01-10 = 46 days, apart from the holding periods."""
    w = metrics_at(worked_example_trades, worked_example_resolutions, worked_example_as_of["m1_unresolved"])[wallet_w]  # T before M1
    assert [(age.key, age.days) for age in w.open_position_ages] == [(position_a, Decimal("46"))]  # A's age
    assert position_a not in [p.key for p in w.holding_periods]  # kept separate from FR-16


def test_fr17_age_is_measured_from_the_first_buy_not_a_later_one():
    """FR-17: buys on day 0 and day 20, T on day 50: the age is 50 days from the first buy."""
    trades = [buy("M1", "5", "0.40", 1, day(0)), buy("M1", "5", "0.60", 2, day(20))]  # two buys, still held
    w = metrics_at(trades, [], day(50))["0xw"]  # open at T
    assert w.open_position_ages[0].days == Decimal("50")  # T - first buy


# --- FR-18: empty, never zero -----------------------------------------------


def test_fr18_no_closed_positions_gives_an_empty_win_rate_and_holding_period():
    """FR-18: a wallet with only an open position has nothing to divide or average, so its metrics are empty, not zero."""
    trades = [buy("M1", "10", "0.40", 1, day(0))]  # one open position
    w = metrics_at(trades, [], later)["0xw"]  # open at T
    assert w.counted_closed_positions == ()  # nothing to divide by
    assert w.win_rate is None  # empty, not 0
    assert w.mean_holding_days is None  # empty, not 0
    assert w.median_holding_days is None  # empty, not 0
    assert w.open_position_count == 1  # the open position is still reported (FR-13)


def test_fr18_only_incomplete_positions_gives_an_empty_win_rate():
    """FR-18: a wallet whose only closed position is incomplete has nothing left to divide, so the win rate is empty."""
    trades = [sell("M1", "10", "0.70", 1, day(3))]  # sold shares bought before the window
    w = metrics_at(trades, [], later)["0xw"]  # closed (no shares) and incomplete
    assert w.incomplete_position_count == 1  # reported (FR-13)
    assert w.win_rate is None  # empty, not 0
    assert w.mean_holding_days is None  # empty, not 0


# --- NFR-2: exact decimals --------------------------------------------------


def test_metrics_stay_exact_decimals(worked_example_trades, worked_example_resolutions, worked_example_as_of):
    """NFR-2: win rate and holding days are Decimals, never floats."""
    w = metrics_at(worked_example_trades, worked_example_resolutions, worked_example_as_of["m1_resolved"])[wallet_w]  # the worked example
    assert all(isinstance(v, Decimal) for v in (w.win_rate, w.mean_holding_days, w.median_holding_days))  # exact
