"""Step 4, first half: realized PNL from FIFO sale matches and from market resolution.

Implements FR-6, FR-7 and FR-11 of docs/specs/pnl-calculation.md (#110). FR-6
(oldest lot first) is applied where sales are matched, in
services.positions.remove_sold_shares (#108); this module prices those matches
(FR-7) and adds the payout on lots still held when the market has resolved by
T (FR-11). Unrealized PNL, wallet totals and the incomplete flag (FR-12 to
FR-15) belong to #111.

All figures are PNL before fees: open question Q2 (#107) has not said whether
SonarX's tables record trading fees per trade.
"""
from __future__ import annotations  # allow modern type hints

from collections.abc import Mapping  # positions and statuses from #108 and #109
from dataclasses import dataclass  # plain records
from decimal import Decimal  # exact PNL (NFR-2)

from services.positions import Lot, Position, PositionKey, SaleMatch, zero  # positions built in #108
from services.resolutions import PositionStatus, Resolution  # statuses set in #109


@dataclass(frozen=True)  # a priced draw is a fact about the past
class SaleRealization:
    """Realized PNL from one sale match: shares one sell took from one lot (FR-7)."""

    match: SaleMatch  # the draw it prices, kept for tracing (NFR-3)
    pnl: Decimal  # (sale price - lot price) x shares


@dataclass(frozen=True)  # a priced lot is a fact about T
class ResolutionRealization:
    """Realized PNL from one lot still held when its market resolved by T (FR-11)."""

    lot: Lot  # the lot it prices, kept for tracing (NFR-3)
    payout_per_share: Decimal  # read from the resolution data
    pnl: Decimal  # (payout per share - lot price) x shares


@dataclass(frozen=True)  # a result describes one moment T
class RealizedPnl:
    """A position's realized PNL as of T, with every term that produced it (NFR-3)."""

    key: PositionKey  # wallet, market and outcome token
    from_sales: tuple[SaleRealization, ...]  # FR-7 terms, in the order the sales were matched
    from_resolution: tuple[ResolutionRealization, ...]  # FR-11 terms, oldest lot first; empty if unresolved

    @property
    def sales_total(self) -> Decimal:
        """Return the realized PNL locked in by sales."""
        return sum((term.pnl for term in self.from_sales), zero)  # exact sum starting from Decimal zero

    @property
    def resolution_total(self) -> Decimal:
        """Return the realized PNL locked in by the market resolving."""
        return sum((term.pnl for term in self.from_resolution), zero)  # exact sum starting from Decimal zero

    @property
    def total(self) -> Decimal:
        """Return the position's realized PNL: sales plus resolution."""
        return self.sales_total + self.resolution_total  # the spec's realized PNL formula


def price_sale_match(match: SaleMatch) -> SaleRealization:
    """FR-7: shares sold from a lot realize (sale price - lot price) x shares sold from that lot."""
    pnl = (match.sale_price - match.lot_price) * match.shares  # gain or loss on this draw
    return SaleRealization(match=match, pnl=pnl)  # keep the draw with its PNL


def payout_for(position: Position, resolution: Resolution) -> Decimal:
    """Return the payout per share for the position's outcome token, read from the resolution data."""
    if resolution.market != position.market:  # a resolution only prices its own market
        raise ValueError(f"resolution for {resolution.market!r} applied to a position in {position.market!r}")  # bad call, stop
    if position.outcome_token not in resolution.payout_per_share:  # never guess a payout (FR-11, Q5)
        raise ValueError(  # stop loudly instead of assuming 1.00 or 0.00
            f"resolution for {resolution.market!r} has no payout for outcome token {position.outcome_token!r}"  # what is missing
        )  # end of the error
    return resolution.payout_per_share[position.outcome_token]  # payout from the data


def price_held_lots(position: Position, resolution: Resolution) -> tuple[ResolutionRealization, ...]:
    """FR-11: every lot still held realizes (payout per share - lot price) x shares."""
    payout = payout_for(position, resolution)  # one payout for the whole position
    return tuple(  # one term per remaining lot, oldest first
        ResolutionRealization(lot=lot, payout_per_share=payout, pnl=(payout - lot.price) * lot.shares)  # price the lot
        for lot in position.lots  # lots left after every sale
    )  # end of the terms


def realized_pnl(position: Position, status: PositionStatus) -> RealizedPnl:
    """Return one position's realized PNL as of T: its priced sales, plus its held lots if resolved by T."""
    if status.key != position.key:  # the status must describe this position
        raise ValueError(f"status for {status.key} applied to position {position.key}")  # bad call, stop
    from_sales = tuple(price_sale_match(match) for match in position.sale_matches)  # FR-7 on every draw
    if status.resolution is None:  # unresolved as of T: nothing more is locked in
        return RealizedPnl(key=position.key, from_sales=from_sales, from_resolution=())  # sales only
    from_resolution = price_held_lots(position, status.resolution)  # FR-11: market resolved at or before T
    return RealizedPnl(key=position.key, from_sales=from_sales, from_resolution=from_resolution)  # both parts


def compute_realized_pnl(
    positions: Mapping[PositionKey, Position],  # positions from build_positions at T
    statuses: Mapping[PositionKey, PositionStatus],  # statuses from set_status at the same T
) -> dict[PositionKey, RealizedPnl]:
    """Return every position's realized PNL as of T, keyed like the positions."""
    missing = set(positions) - set(statuses)  # every position needs a status from the same run
    if missing:  # a position without a status cannot be priced
        raise ValueError(f"positions without a status: {sorted(missing)}")  # bad call, stop
    return {key: realized_pnl(position, statuses[key]) for key, position in positions.items()}  # one result each
