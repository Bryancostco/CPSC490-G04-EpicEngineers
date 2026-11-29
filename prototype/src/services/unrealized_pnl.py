"""Step 4, second half: unrealized PNL for open positions, zero for closed ones.

Implements FR-12 and FR-13 of docs/specs/pnl-calculation.md (#111). Open
positions mark every lot still held at the outcome token's latest price;
closed positions carry zero unrealized PNL, whether they closed by resolution
(FR-8) or by selling out (FR-9).

Where the latest price comes from is open question Q3 (#107). Until it is
answered, callers pass the latest price per outcome token in, and tests use a
fixture value. A missing price raises an error instead of being guessed.

All figures are PNL before fees: open question Q2 (#107) is still open.
"""
from __future__ import annotations  # allow modern type hints

from collections.abc import Mapping  # positions, statuses and prices from earlier steps
from dataclasses import dataclass  # plain records
from decimal import Decimal  # exact PNL (NFR-2)

from services.positions import Lot, Position, PositionKey, zero  # positions built in #108
from services.resolutions import PositionStatus, open_status  # statuses set in #109


@dataclass(frozen=True)  # a marked lot is a fact about T
class UnrealizedTerm:
    """Unrealized PNL from one lot still held in an open position (FR-12)."""

    lot: Lot  # the lot it marks, kept for tracing (NFR-3)
    latest_price: Decimal  # the outcome token's latest price at or before T
    pnl: Decimal  # (latest price - lot price) x shares


@dataclass(frozen=True)  # a result describes one moment T
class UnrealizedPnl:
    """A position's unrealized PNL as of T, with every term that produced it (NFR-3)."""

    key: PositionKey  # wallet, market and outcome token
    terms: tuple[UnrealizedTerm, ...]  # FR-12 terms, oldest lot first; empty when closed (FR-13)

    @property
    def total(self) -> Decimal:
        """Return the position's unrealized PNL."""
        return sum((term.pnl for term in self.terms), zero)  # exact sum starting from Decimal zero


def latest_price_for(position: Position, latest_prices: Mapping[str, Decimal]) -> Decimal:
    """Return the latest price for the position's outcome token, refusing to guess one (Q3)."""
    if position.outcome_token not in latest_prices:  # never mark at a made up price
        raise ValueError(f"no latest price for outcome token {position.outcome_token!r}; see open question Q3")  # stop loudly
    return latest_prices[position.outcome_token]  # price supplied by the caller


def mark_held_lots(position: Position, latest_price: Decimal) -> tuple[UnrealizedTerm, ...]:
    """FR-12: every lot still held is marked at (latest price - lot price) x shares."""
    return tuple(  # one term per remaining lot, oldest first
        UnrealizedTerm(lot=lot, latest_price=latest_price, pnl=(latest_price - lot.price) * lot.shares)  # mark the lot
        for lot in position.lots  # lots left after every sale
    )  # end of the terms


def unrealized_pnl(position: Position, status: PositionStatus, latest_prices: Mapping[str, Decimal]) -> UnrealizedPnl:
    """Return one position's unrealized PNL as of T: marked lots if open (FR-12), zero if closed (FR-13)."""
    if status.key != position.key:  # the status must describe this position
        raise ValueError(f"status for {status.key} applied to position {position.key}")  # bad call, stop
    if status.status != open_status:  # FR-13: a closed position has nothing unrealized
        return UnrealizedPnl(key=position.key, terms=())  # zero
    terms = mark_held_lots(position, latest_price_for(position, latest_prices))  # FR-12: open at T
    return UnrealizedPnl(key=position.key, terms=terms)  # marked lots


def compute_unrealized_pnl(
    positions: Mapping[PositionKey, Position],  # positions from build_positions at T
    statuses: Mapping[PositionKey, PositionStatus],  # statuses from set_status at the same T
    latest_prices: Mapping[str, Decimal],  # outcome token id to latest price at or before T (Q3)
) -> dict[PositionKey, UnrealizedPnl]:
    """Return every position's unrealized PNL as of T, keyed like the positions."""
    missing = set(positions) - set(statuses)  # every position needs a status from the same run
    if missing:  # a position without a status cannot be marked
        raise ValueError(f"positions without a status: {sorted(missing)}")  # bad call, stop
    return {key: unrealized_pnl(position, statuses[key], latest_prices) for key, position in positions.items()}  # one result each
