"""Tests for #111: unrealized PNL, wallet totals and the incomplete flag, FR-12 to FR-15 of docs/specs/pnl-calculation.md.

Every expected number comes from the spec's "Worked example, computed by hand".
The latest price (0.55 for M1_YES) is a fixture value until open question Q3
(#107) says where it lives. Each test is written so it fails if its
requirement is removed from the code. All PNL is before fees (Q2, #107).
"""
from datetime import datetime, timezone  # times for hand built cases
from decimal import Decimal  # exact numbers (NFR-2)

import pytest  # error assertions

from services.positions import Trade, build_positions  # positions from #108
from services.realized_pnl import compute_realized_pnl  # realized PNL from #110
from services.resolutions import closed_status, open_status, set_status  # statuses from #109
from services.unrealized_pnl import compute_unrealized_pnl  # code under test (FR-12, FR-13)
from services.wallet_totals import compute_wallet_totals  # code under test (FR-14, FR-15)

# Keys of the worked example's two positions.
wallet_w = "0xwallet_w"  # the spec's made up proxy wallet W
position_a = (wallet_w, "M1", "M1_YES")  # W holds YES in M1
position_b = (wallet_w, "M2", "M2_NO")  # W holds NO in M2

# One shared time for hand built cases, before the as of time used with them.
some_time = datetime(2026, 1, 1, tzinfo=timezone.utc)
later = datetime(2026, 6, 1, tzinfo=timezone.utc)  # an as of time after some_time


def pnl_at(trades, resolutions, as_of, latest_prices):
    """Run steps 2 to 4 at T and return (positions, statuses, realized, unrealized, wallet totals)."""
    positions = build_positions(trades, as_of=as_of)  # step 2 at T
    statuses = set_status(positions, resolutions, as_of)  # step 3 at T
    realized = compute_realized_pnl(positions, statuses)  # step 4, realized half (#110)
    unrealized = compute_unrealized_pnl(positions, statuses, latest_prices)  # step 4, unrealized half
    totals = compute_wallet_totals(positions, realized, unrealized)  # step 4, wallet totals
    return positions, statuses, realized, unrealized, totals  # everything a test may check


# --- FR-12: open positions are marked at the latest price -------------------


def test_fr12_open_position_marks_remaining_lots_at_the_latest_price(
    worked_example_trades, worked_example_resolutions, worked_example_as_of, worked_example_latest_prices
):
    """FR-12: with M1 unresolved, A's remaining L2 (30 @ 0.60) marked at 0.55 gives (0.55 - 0.60) x 30 = -1.50."""
    _, statuses, realized, unrealized, _ = pnl_at(
        worked_example_trades, worked_example_resolutions, worked_example_as_of["m1_unresolved"], worked_example_latest_prices
    )  # T before M1 resolves
    assert statuses[position_a].status == open_status  # FR-10 sets A open, so FR-12 applies
    assert [(t.lot.shares, t.lot.price, t.latest_price, t.pnl) for t in unrealized[position_a].terms] == [
        (Decimal("30"), Decimal("0.60"), Decimal("0.55"), Decimal("-1.50"))  # the spec's open case
    ]  # one term per remaining lot
    assert unrealized[position_a].total == Decimal("-1.50")  # spec: unrealized -1.50
    assert realized[position_a].total + unrealized[position_a].total == Decimal("30.50")  # spec: total 30.50


def test_fr12_sums_every_remaining_lot():
    """FR-12: an open position with two lots marks each one: (0.50 - 0.40) x 10 + (0.50 - 0.60) x 5 = 0.50."""
    trades = [  # two buys, no sale, market never resolves
        Trade("0xw", "M1", "M1_YES", "buy", Decimal("10"), Decimal("0.40"), 1, 0, some_time),  # L1
        Trade("0xw", "M1", "M1_YES", "buy", Decimal("5"), Decimal("0.60"), 2, 0, some_time),  # L2
    ]  # end of trades
    _, _, _, unrealized, _ = pnl_at(trades, [], later, {"M1_YES": Decimal("0.50")})  # open at T
    assert [t.pnl for t in unrealized[("0xw", "M1", "M1_YES")].terms] == [Decimal("1.00"), Decimal("-0.50")]  # per lot
    assert unrealized[("0xw", "M1", "M1_YES")].total == Decimal("0.50")  # the sum


def test_fr12_refuses_an_open_position_without_a_latest_price(
    worked_example_trades, worked_example_resolutions, worked_example_as_of
):
    """FR-12 needs a latest price; until Q3 is answered a missing one is an error, never a guess."""
    with pytest.raises(ValueError, match="no latest price"):  # stop loudly
        pnl_at(worked_example_trades, worked_example_resolutions, worked_example_as_of["m1_unresolved"], {})  # no prices


# --- FR-13: closed positions carry zero unrealized PNL ----------------------


def test_fr13_resolved_position_has_zero_unrealized_even_with_lots_and_a_price(
    worked_example_trades, worked_example_resolutions, worked_example_as_of, worked_example_latest_prices
):
    """FR-13: once M1 resolves, A still holds 30 shares and a latest price exists, but unrealized is 0.00 (spec)."""
    positions, statuses, realized, unrealized, _ = pnl_at(
        worked_example_trades, worked_example_resolutions, worked_example_as_of["m1_resolved"], worked_example_latest_prices
    )  # T after M1 resolves
    assert statuses[position_a].status == closed_status  # FR-8 closed it
    assert positions[position_a].shares_held() == Decimal("30")  # lots are still there to be (wrongly) marked
    assert unrealized[position_a].terms == ()  # nothing marked
    assert unrealized[position_a].total == Decimal("0")  # spec: unrealized 0.00
    assert realized[position_a].total == Decimal("44.00")  # spec: realized 44.00, total 44.00


def test_fr13_position_b_is_closed_with_zero_unrealized(
    worked_example_trades, worked_example_resolutions, worked_example_as_of
):
    """FR-13: B (200 NO @ 0.25, M2 resolved YES) is closed, unrealized 0.00, even with a latest NO price supplied."""
    _, statuses, _, unrealized, _ = pnl_at(
        worked_example_trades,
        worked_example_resolutions,
        worked_example_as_of["m1_unresolved"],  # M2 has resolved by this T
        {"M1_YES": Decimal("0.55"), "M2_NO": Decimal("0.10")},  # a price that FR-13 must ignore
    )  # end of the run
    assert statuses[position_b].status == closed_status  # FR-8 closed it
    assert unrealized[position_b].total == Decimal("0")  # spec: unrealized 0.00


# --- FR-14: wallet totals ---------------------------------------------------


def test_fr14_wallet_totals_with_m1_unresolved(
    worked_example_trades, worked_example_resolutions, worked_example_as_of, worked_example_latest_prices
):
    """FR-14: realized 32.00 - 50.00 = -18.00, unrealized -1.50, total -19.50 (spec wallet table)."""
    *_, totals = pnl_at(
        worked_example_trades, worked_example_resolutions, worked_example_as_of["m1_unresolved"], worked_example_latest_prices
    )  # T before M1 resolves
    w = totals[wallet_w]  # wallet W
    assert (w.realized_pnl, w.unrealized_pnl, w.total_pnl) == (Decimal("-18.00"), Decimal("-1.50"), Decimal("-19.50"))
    assert w.positions == (position_a, position_b)  # both positions were totalled


def test_fr14_wallet_totals_with_m1_resolved(
    worked_example_trades, worked_example_resolutions, worked_example_as_of, worked_example_latest_prices
):
    """FR-14: realized 44.00 - 50.00 = -6.00, unrealized 0.00, total -6.00 (spec wallet table)."""
    *_, totals = pnl_at(
        worked_example_trades, worked_example_resolutions, worked_example_as_of["m1_resolved"], worked_example_latest_prices
    )  # T after M1 resolves
    w = totals[wallet_w]  # wallet W
    assert (w.realized_pnl, w.unrealized_pnl, w.total_pnl) == (Decimal("-6.00"), Decimal("0"), Decimal("-6.00"))


def test_fr14_totals_are_per_wallet():
    """FR-14 sums across one wallet's positions only: a second wallet gets its own totals."""
    trades = [  # two wallets, one open position each
        Trade("0xa", "M1", "M1_YES", "buy", Decimal("10"), Decimal("0.40"), 1, 0, some_time),  # wallet a
        Trade("0xb", "M1", "M1_YES", "buy", Decimal("10"), Decimal("0.60"), 2, 0, some_time),  # wallet b
    ]  # end of trades
    *_, totals = pnl_at(trades, [], later, {"M1_YES": Decimal("0.50")})  # both open at T
    assert totals["0xa"].unrealized_pnl == Decimal("1.00")  # (0.50 - 0.40) x 10
    assert totals["0xb"].unrealized_pnl == Decimal("-1.00")  # (0.50 - 0.60) x 10
    assert totals["0xa"].total_pnl == Decimal("1.00")  # realized is zero, so total equals unrealized


# --- FR-15: the incomplete flag ---------------------------------------------


def test_fr15_an_incomplete_position_flags_the_wallet():
    """FR-15: a sell with no lot to match (FR-5) makes one position incomplete, so the wallet's totals are flagged."""
    trades = [  # wallet x: one complete position and one incomplete one
        Trade("0xx", "M1", "M1_YES", "buy", Decimal("10"), Decimal("0.40"), 1, 0, some_time),  # complete
        Trade("0xx", "M2", "M2_YES", "sell", Decimal("30"), Decimal("0.70"), 2, 0, some_time),  # bought before the window
    ]  # end of trades
    positions, *_, totals = pnl_at(trades, [], later, {"M1_YES": Decimal("0.50")})  # both unresolved at T
    assert positions[("0xx", "M2", "M2_YES")].incomplete  # FR-5 marked it
    assert totals["0xx"].incomplete is True  # FR-15: the wallet is flagged
    assert totals["0xx"].incomplete_positions == (("0xx", "M2", "M2_YES"),)  # and says which position did it


def test_fr15_a_wallet_with_only_complete_positions_is_not_flagged(
    worked_example_trades, worked_example_resolutions, worked_example_as_of, worked_example_latest_prices
):
    """FR-15 control: wallet W has no incomplete position, so its totals are not flagged."""
    *_, totals = pnl_at(
        worked_example_trades, worked_example_resolutions, worked_example_as_of["m1_unresolved"], worked_example_latest_prices
    )  # the worked example
    assert totals[wallet_w].incomplete is False  # nothing to flag
    assert totals[wallet_w].incomplete_positions == ()  # no position set it


# --- NFR-2: exact decimals --------------------------------------------------


def test_totals_stay_exact_decimals(
    worked_example_trades, worked_example_resolutions, worked_example_as_of, worked_example_latest_prices
):
    """NFR-2: every wallet figure is a Decimal, never a float."""
    *_, totals = pnl_at(
        worked_example_trades, worked_example_resolutions, worked_example_as_of["m1_unresolved"], worked_example_latest_prices
    )  # the worked example
    w = totals[wallet_w]  # wallet W
    assert all(isinstance(value, Decimal) for value in (w.realized_pnl, w.unrealized_pnl, w.total_pnl))  # exact
