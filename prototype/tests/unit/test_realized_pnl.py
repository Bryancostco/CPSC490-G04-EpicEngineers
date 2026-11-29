"""Tests for #110: FIFO sale matching and realized PNL, FR-6, FR-7 and FR-11 of docs/specs/pnl-calculation.md.

Every expected number comes from the spec's "Worked example, computed by hand".
Each test is written so it fails if its requirement is removed from the code.
All PNL is before fees until open question Q2 (#107) is answered.
"""
from datetime import datetime, timezone  # times for hand built cases
from decimal import Decimal  # exact numbers (NFR-2)

import pytest  # error assertions

from services.positions import Trade, build_positions  # positions from #108
from services.realized_pnl import compute_realized_pnl  # the code under test
from services.resolutions import Resolution, set_status  # statuses from #109

# Keys of the worked example's two positions.
position_a = ("0xwallet_w", "M1", "M1_YES")  # W holds YES in M1
position_b = ("0xwallet_w", "M2", "M2_NO")  # W holds NO in M2

# One shared time for hand built cases, before every as of time used with them.
some_time = datetime(2026, 1, 1, tzinfo=timezone.utc)
later = datetime(2026, 6, 1, tzinfo=timezone.utc)  # an as of time after some_time
hand_built = ("0xw", "M1", "M1_YES")  # key of the single position in hand built cases


def realized_at(trades, resolutions, as_of):
    """Run steps 2 to 4 at T and return (positions, realized PNL per position)."""
    positions = build_positions(trades, as_of=as_of)  # step 2 at T
    statuses = set_status(positions, resolutions, as_of)  # step 3 at T
    return positions, compute_realized_pnl(positions, statuses)  # step 4, realized half


def draws(realized):
    """Return each priced sale draw as (shares, lot price, PNL), in match order."""
    return [(term.match.shares, term.match.lot_price, term.pnl) for term in realized.from_sales]  # plain tuples


# --- FR-6: oldest lot first -------------------------------------------------


def test_fr6_the_sale_takes_all_of_the_oldest_lot_before_the_next(
    worked_example_trades, worked_example_resolutions, worked_example_as_of
):
    """FR-6: the t3 sale of 120 takes all 100 of L1 @ 0.40, then 20 of L2 @ 0.60, realizing 32.00 (spec table)."""
    positions, realized = realized_at(worked_example_trades, worked_example_resolutions, worked_example_as_of["m1_unresolved"])  # T before M1 resolves
    assert draws(realized[position_a]) == [  # the spec's sale table, row by row
        (Decimal("100"), Decimal("0.40"), Decimal("30.00")),  # L1: (0.70 - 0.40) x 100
        (Decimal("20"), Decimal("0.60"), Decimal("2.00")),  # L2: (0.70 - 0.60) x 20
    ]  # newest first would draw 50 @ 0.60 then 70 @ 0.40 and realize 26.00
    assert realized[position_a].sales_total == Decimal("32.00")  # sale total
    assert [(lot.shares, lot.price) for lot in positions[position_a].lots] == [(Decimal("30"), Decimal("0.60"))]  # L2: 30 left


def test_fr6_moves_to_the_next_lot_only_when_the_current_one_is_empty():
    """FR-6: a sale smaller than the oldest lot draws only from that lot and leaves the newer lot whole."""
    trades = [  # two lots, then a sale that fits inside the first
        Trade("0xw", "M1", "M1_YES", "buy", Decimal("100"), Decimal("0.40"), 1, 0, some_time),  # L1
        Trade("0xw", "M1", "M1_YES", "buy", Decimal("50"), Decimal("0.60"), 2, 0, some_time),  # L2
        Trade("0xw", "M1", "M1_YES", "sell", Decimal("60"), Decimal("0.70"), 3, 0, some_time),  # 60 < 100
    ]  # end of trades
    positions, realized = realized_at(trades, [], later)  # no resolutions
    assert draws(realized[hand_built]) == [(Decimal("60"), Decimal("0.40"), Decimal("18.00"))]  # one draw, from L1
    assert [(lot.shares, lot.price) for lot in positions[hand_built].lots] == [  # both lots remain, oldest first
        (Decimal("40"), Decimal("0.40")),  # L1 partly used
        (Decimal("50"), Decimal("0.60")),  # L2 untouched
    ]  # end of lots


# --- FR-7: realized PNL from sales -------------------------------------------


def test_fr7_each_draw_adds_sale_price_minus_lot_price_times_shares(
    worked_example_trades, worked_example_resolutions, worked_example_as_of
):
    """FR-7: with M1 unresolved, position A's realized PNL is the sale's 30.00 + 2.00 = 32.00 and nothing else."""
    _, realized = realized_at(worked_example_trades, worked_example_resolutions, worked_example_as_of["m1_unresolved"])  # T before M1 resolves
    assert [term.pnl for term in realized[position_a].from_sales] == [Decimal("30.00"), Decimal("2.00")]  # one term per lot
    assert realized[position_a].from_resolution == ()  # FR-11 does not apply yet
    assert realized[position_a].total == Decimal("32.00")  # spec: open case, realized 32.00


def test_fr7_a_sale_below_the_lot_price_realizes_a_loss():
    """FR-7: the formula is signed, so selling under cost lowers realized PNL."""
    trades = [  # buy high, sell low
        Trade("0xw", "M1", "M1_YES", "buy", Decimal("100"), Decimal("0.60"), 1, 0, some_time),  # cost 60.00
        Trade("0xw", "M1", "M1_YES", "sell", Decimal("100"), Decimal("0.45"), 2, 0, some_time),  # proceeds 45.00
    ]  # end of trades
    _, realized = realized_at(trades, [], later)  # no resolutions
    assert realized[hand_built].total == Decimal("-15.00")  # (0.45 - 0.60) x 100


# --- FR-11: realized PNL from resolution -------------------------------------


def test_fr11_resolution_adds_the_payout_on_every_lot_still_held(
    worked_example_trades, worked_example_resolutions, worked_example_as_of
):
    """FR-11: with M1 resolved YES, A adds (1.00 - 0.60) x 30 = 12.00 for 44.00; B realizes (0.00 - 0.25) x 200 = -50.00."""
    _, realized = realized_at(worked_example_trades, worked_example_resolutions, worked_example_as_of["m1_resolved"])  # T after M1 resolves
    assert [term.pnl for term in realized[position_a].from_resolution] == [Decimal("12.00")]  # L2: 30 @ 0.60 paid 1.00
    assert realized[position_a].total == Decimal("44.00")  # spec: resolved case, realized 44.00
    assert realized[position_b].total == Decimal("-50.00")  # spec: position B, NO loses
    assert realized[position_a].total + realized[position_b].total == Decimal("-6.00")  # spec: wallet W realized, M1 resolved


def test_fr11_applies_as_soon_as_the_market_resolves_by_t(
    worked_example_trades, worked_example_resolutions, worked_example_as_of
):
    """FR-11: M2 resolved before the earlier T, so B's -50.00 is already realized while A's market is still open."""
    _, realized = realized_at(worked_example_trades, worked_example_resolutions, worked_example_as_of["m1_unresolved"])  # T between the resolutions
    assert realized[position_b].total == Decimal("-50.00")  # B: no sales, all from resolution
    assert realized[position_a].total + realized[position_b].total == Decimal("-18.00")  # spec: wallet W realized, M1 unresolved


def test_fr11_uses_the_payout_from_the_resolution_data():
    """FR-11 reads the payout per share from the data, so a 0.50 payout (open question Q5) is priced at 0.50."""
    trades = [Trade("0xw", "M1", "M1_YES", "buy", Decimal("100"), Decimal("0.40"), 1, 0, some_time)]  # 100 @ 0.40
    resolutions = [Resolution("M1", some_time, {"M1_YES": Decimal("0.50"), "M1_NO": Decimal("0.50")})]  # split payout
    _, realized = realized_at(trades, resolutions, later)  # T after the resolution
    assert realized[hand_built].total == Decimal("10.00")  # (0.50 - 0.40) x 100


def test_fr11_refuses_a_resolution_without_a_payout_for_the_token():
    """FR-11: a missing payout is an error, never a guessed 1.00 or 0.00."""
    trades = [Trade("0xw", "M1", "M1_YES", "buy", Decimal("100"), Decimal("0.40"), 1, 0, some_time)]  # 100 @ 0.40
    resolutions = [Resolution("M1", some_time, {"M1_NO": Decimal("1.00")})]  # no YES payout recorded
    with pytest.raises(ValueError, match="no payout"):  # stop loudly
        realized_at(trades, resolutions, later)  # T after the resolution


# --- Whole worked example and tracing ---------------------------------------


def test_cash_check_for_the_resolved_case(worked_example_trades, worked_example_resolutions, worked_example_as_of):
    """Spec cash check: A paid 70.00, got 84.00 from the sale and 30.00 at resolution, so it ends 44.00 ahead."""
    _, realized = realized_at(worked_example_trades, worked_example_resolutions, worked_example_as_of["m1_resolved"])  # T after M1 resolves
    paid = Decimal("100") * Decimal("0.40") + Decimal("50") * Decimal("0.60")  # 70.00
    received = Decimal("120") * Decimal("0.70") + Decimal("30") * Decimal("1.00")  # 84.00 + 30.00
    assert realized[position_a].total == received - paid  # 44.00 either way


def test_every_realized_term_traces_back_to_its_trades(
    worked_example_trades, worked_example_resolutions, worked_example_as_of
):
    """NFR-3: each sale term names its sell and buy, and each resolution term names its lot's buy."""
    _, realized = realized_at(worked_example_trades, worked_example_resolutions, worked_example_as_of["m1_resolved"])  # T after M1 resolves
    sale_terms = realized[position_a].from_sales  # the two FR-7 terms
    assert [term.match.buy.block_number for term in sale_terms] == [100, 200]  # L1's buy, then L2's buy
    assert {term.match.sell.block_number for term in sale_terms} == {300}  # both from the t3 sell
    assert realized[position_a].from_resolution[0].lot.buy.block_number == 200  # the held lot came from t2


def test_realized_pnl_stays_an_exact_decimal(worked_example_trades, worked_example_resolutions, worked_example_as_of):
    """NFR-2: realized PNL is a Decimal, never binary floating point."""
    _, realized = realized_at(worked_example_trades, worked_example_resolutions, worked_example_as_of["m1_resolved"])  # T after M1 resolves
    assert all(isinstance(result.total, Decimal) for result in realized.values())  # exact types
