"""Step 5, trading behavior: win rate, holding period of closed positions and age of open positions.

Implements FR-12, FR-13 and FR-16 to FR-18 of docs/specs/trader-ranking.md
(#118). It reads only step 4's output (each position's status, realized PNL
and incomplete flag) plus the trades behind it, as the spec requires, and
keeps the positions behind every figure (NFR-3).

- FR-12: win rate = winning positions / closed positions that are not incomplete.
- FR-13: open and incomplete positions are left out of the win rate and the
  holding period, and counted separately.
- FR-16: holding period = close time - first buy time, in days, with the mean
  and the median. The close time is the trade that took the lots to zero
  shares or, if the market resolved first, the resolution time.
- FR-17: an open position's age is T - first buy time, reported separately.
- FR-18: a metric with nothing to divide or average is None, never zero.

Holding period is per position, as FR-16 says; open question Q4 asks whether
it should be per lot. Which wallets count as "ranked" (FR-11) is open question
Q5, so this module computes the metrics for every wallet it is given.
"""
from __future__ import annotations  # allow modern type hints

from collections.abc import Mapping  # results from earlier steps
from dataclasses import dataclass  # plain records
from datetime import datetime, timedelta  # trade, resolution and as of times
from decimal import Decimal  # exact ratios and days (NFR-2)

from services.positions import Position, PositionKey, Trade, buy_side, zero  # positions built in #108
from services.realized_pnl import RealizedPnl  # realized PNL from #110
from services.resolutions import PositionStatus, Resolution, open_status  # statuses set in #109

# Seconds in a day, as an exact decimal, to turn a time difference into days.
seconds_per_day = Decimal("86400")


@dataclass(frozen=True)  # a holding period describes one closed position
class HoldingPeriod:
    """One closed position's holding period (FR-16), with the times that set it (NFR-3)."""

    key: PositionKey  # wallet, market and outcome token
    first_buy_time: datetime  # block time of the position's first buy
    close_time: datetime  # zeroing trade, or the resolution if the market resolved first
    days: Decimal  # close time - first buy time, in days


@dataclass(frozen=True)  # an age describes one open position at T
class OpenPositionAge:
    """One open position's age at T (FR-17), kept apart from the holding periods."""

    key: PositionKey  # wallet, market and outcome token
    first_buy_time: datetime  # block time of the position's first buy
    days: Decimal  # T - first buy time, in days


@dataclass(frozen=True)  # metrics describe one moment T
class WalletTradingMetrics:
    """One proxy wallet's win rate, holding period and open position ages as of T."""

    wallet: str  # proxy wallet address
    winning_positions: tuple[PositionKey, ...]  # closed, not incomplete, realized PNL > 0
    counted_closed_positions: tuple[PositionKey, ...]  # closed and not incomplete: the win rate's denominator
    open_positions: tuple[PositionKey, ...]  # left out of win rate and holding period (FR-13)
    incomplete_positions: tuple[PositionKey, ...]  # left out of win rate and holding period (FR-13)
    holding_periods: tuple[HoldingPeriod, ...]  # one per counted closed position (FR-16)
    open_position_ages: tuple[OpenPositionAge, ...]  # one per open position (FR-17)

    @property
    def win_rate(self) -> Decimal | None:
        """FR-12: winning positions / closed positions that are not incomplete; None if there are none (FR-18)."""
        if not self.counted_closed_positions:  # FR-18: nothing to divide
            return None  # empty, never zero
        return Decimal(len(self.winning_positions)) / Decimal(len(self.counted_closed_positions))  # exact ratio

    @property
    def open_position_count(self) -> int:
        """FR-13: the number of open positions."""
        return len(self.open_positions)  # count

    @property
    def incomplete_position_count(self) -> int:
        """FR-13: the number of incomplete positions."""
        return len(self.incomplete_positions)  # count

    @property
    def mean_holding_days(self) -> Decimal | None:
        """FR-16: mean holding period in days; None if no closed position counts (FR-18)."""
        return mean([period.days for period in self.holding_periods])  # empty list gives None

    @property
    def median_holding_days(self) -> Decimal | None:
        """FR-16: median holding period in days; None if no closed position counts (FR-18)."""
        return median([period.days for period in self.holding_periods])  # empty list gives None


def to_days(delta: timedelta) -> Decimal:
    """Return a time difference in days as an exact decimal, without going through float (NFR-2)."""
    seconds = Decimal(delta.days) * seconds_per_day + Decimal(delta.seconds) + Decimal(delta.microseconds) / Decimal(1_000_000)  # exact
    return seconds / seconds_per_day  # days


def mean(values: list[Decimal]) -> Decimal | None:
    """Return the mean, or None when there is nothing to average (FR-18)."""
    if not values:  # FR-18: nothing to average
        return None  # empty, never zero
    return sum(values, zero) / Decimal(len(values))  # exact mean


def median(values: list[Decimal]) -> Decimal | None:
    """Return the median, or None when there is nothing to average (FR-18)."""
    if not values:  # FR-18: nothing to average
        return None  # empty, never zero
    ordered = sorted(values)  # smallest first
    middle = len(ordered) // 2  # index of the upper middle value
    if len(ordered) % 2 == 1:  # odd count: one middle value
        return ordered[middle]  # the middle
    return (ordered[middle - 1] + ordered[middle]) / Decimal(2)  # even count: mean of the two middle values


def first_buy_time(position: Position) -> datetime | None:
    """Return the block time of the position's first buy, or None if it has no buy."""
    for trade in position.trades:  # trades are kept in chain order (FR-2)
        if trade.side == buy_side:  # the first buy
            return trade.block_time  # its time
    return None  # sells only (an incomplete position)


def last_zeroing_time(trades: list[Trade]) -> datetime | None:
    """Return the time of the trade that took the lots to zero shares, if the lots end at zero.

    Shares held are tracked the way positions.remove_sold_shares draws them:
    a sell never takes the lots below zero (FR-5). Returns None when the lots
    hold shares after the last trade.
    """
    held = zero  # shares in the lots
    zeroed_at: datetime | None = None  # when the lots last went to zero
    for trade in trades:  # chain order (FR-2)
        if trade.side == buy_side:  # a buy refills the lots
            held += trade.shares  # FR-3
            zeroed_at = None  # no longer at zero
        else:  # a sell draws from the lots
            if held > zero and trade.shares >= held:  # this sell empties the lots
                zeroed_at = trade.block_time  # the zeroing trade
            held = max(held - trade.shares, zero)  # FR-5: never below zero
    return zeroed_at if held == zero else None  # only meaningful when the lots end at zero


def close_time(position: Position, resolution: Resolution | None) -> datetime:
    """FR-16: the time of the trade that took the lots to zero or, if the market resolved first, the resolution time."""
    if resolution is not None:  # closed by FR-8
        before_resolution = [trade for trade in position.trades if trade.block_time <= resolution.resolved_at]  # state at resolution
        zeroed_at = last_zeroing_time(before_resolution)  # did the lots reach zero before the market resolved?
        return zeroed_at if zeroed_at is not None else resolution.resolved_at  # zeroing first, else resolution
    zeroed_at = last_zeroing_time(position.trades)  # closed by FR-9: unresolved with zero shares
    if zeroed_at is None:  # a closed, unresolved position must have been sold out
        raise ValueError(f"closed position {position.key} has no zeroing trade and no resolution")  # bad call, stop
    return zeroed_at  # the zeroing trade


def wallet_metrics(
    wallet: str,  # proxy wallet address
    keys: list[PositionKey],  # the wallet's positions, sorted
    positions: Mapping[PositionKey, Position],  # positions from build_positions at T
    statuses: Mapping[PositionKey, PositionStatus],  # statuses from set_status at the same T
    realized: Mapping[PositionKey, RealizedPnl],  # realized PNL from compute_realized_pnl at the same T
    as_of: datetime,  # the as of time T
) -> WalletTradingMetrics:
    """Return one wallet's win rate, holding periods and open position ages as of T."""
    open_keys = tuple(key for key in keys if statuses[key].status == open_status)  # FR-13: counted apart
    incomplete_keys = tuple(key for key in keys if positions[key].incomplete)  # FR-13: counted apart
    counted = tuple(key for key in keys if key not in open_keys and key not in incomplete_keys)  # FR-13: closed, not incomplete
    winners = tuple(key for key in counted if realized[key].total > zero)  # winning position: realized PNL > 0
    periods = []  # FR-16: one per counted closed position
    for key in counted:  # closed and not incomplete
        bought_at = first_buy_time(positions[key])  # start of the holding period
        if bought_at is None:  # a complete closed position always has a buy; guard anyway
            continue  # nothing to measure from
        closed_at = close_time(positions[key], statuses[key].resolution)  # end of the holding period
        periods.append(HoldingPeriod(key=key, first_buy_time=bought_at, close_time=closed_at, days=to_days(closed_at - bought_at)))  # record it
    ages = []  # FR-17: one per open position
    for key in open_keys:  # open at T
        bought_at = first_buy_time(positions[key])  # an open position holds shares, so it has a buy
        if bought_at is None:  # guard anyway
            continue  # nothing to measure from
        ages.append(OpenPositionAge(key=key, first_buy_time=bought_at, days=to_days(as_of - bought_at)))  # T - first buy
    return WalletTradingMetrics(  # build the record
        wallet=wallet,  # proxy wallet address
        winning_positions=winners,  # FR-12 numerator
        counted_closed_positions=counted,  # FR-12 denominator
        open_positions=open_keys,  # FR-13
        incomplete_positions=incomplete_keys,  # FR-13
        holding_periods=tuple(periods),  # FR-16
        open_position_ages=tuple(ages),  # FR-17
    )  # end of the record


def compute_trading_metrics(
    positions: Mapping[PositionKey, Position],  # positions from build_positions at T
    statuses: Mapping[PositionKey, PositionStatus],  # statuses from set_status at the same T
    realized: Mapping[PositionKey, RealizedPnl],  # realized PNL from compute_realized_pnl at the same T
    as_of: datetime,  # the as of time T
) -> dict[str, WalletTradingMetrics]:
    """Return every wallet's win rate, holding period and open position ages as of T, keyed by wallet."""
    missing = (set(positions) - set(statuses)) | (set(positions) - set(realized))  # every position needs both results
    if missing:  # a position without its step 3 and 4 results cannot be measured
        raise ValueError(f"positions without a status and realized PNL: {sorted(missing)}")  # bad call, stop
    keys_by_wallet: dict[str, list[PositionKey]] = {}  # wallet to its positions
    for key, position in positions.items():  # group positions by wallet
        keys_by_wallet.setdefault(position.wallet, []).append(key)  # all of the wallet's positions
    return {  # one record per wallet, positions sorted so reruns match (NFR-1)
        wallet: wallet_metrics(wallet, sorted(keys), positions, statuses, realized, as_of)  # the wallet's metrics
        for wallet, keys in keys_by_wallet.items()  # every wallet
    }  # end of the results
