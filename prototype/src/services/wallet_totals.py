"""Step 4, wallet level: realized, unrealized and total PNL per proxy wallet, and the incomplete flag.

Implements FR-14 and FR-15 of docs/specs/pnl-calculation.md (#111). Totals are
built from the per position results of services.realized_pnl (#110) and
services.unrealized_pnl, and keep those results so every wallet figure can be
traced back to its positions (NFR-3). A wallet is flagged incomplete when any
of its positions is incomplete under FR-5.

All figures are PNL before fees: open question Q2 (#107) is still open.
"""
from __future__ import annotations  # allow modern type hints

from collections.abc import Mapping  # results from earlier steps
from dataclasses import dataclass  # plain records
from decimal import Decimal  # exact PNL (NFR-2)

from services.positions import Position, PositionKey, zero  # positions built in #108
from services.realized_pnl import RealizedPnl  # realized PNL from #110
from services.unrealized_pnl import UnrealizedPnl  # unrealized PNL from this task


@dataclass(frozen=True)  # totals describe one moment T
class WalletTotals:
    """One proxy wallet's PNL totals as of T (FR-14), with the incomplete flag (FR-15)."""

    wallet: str  # proxy wallet address
    realized_pnl: Decimal  # sum of realized PNL across the wallet's positions
    unrealized_pnl: Decimal  # sum of unrealized PNL across the wallet's positions
    incomplete: bool  # True when any position is incomplete under FR-5
    positions: tuple[PositionKey, ...]  # the positions totalled, sorted, for tracing (NFR-3)
    incomplete_positions: tuple[PositionKey, ...]  # the positions that set the flag, sorted

    @property
    def total_pnl(self) -> Decimal:
        """Return realized plus unrealized PNL (FR-14)."""
        return self.realized_pnl + self.unrealized_pnl  # the spec's total PNL formula


def compute_wallet_totals(
    positions: Mapping[PositionKey, Position],  # positions from build_positions at T
    realized: Mapping[PositionKey, RealizedPnl],  # from compute_realized_pnl at the same T
    unrealized: Mapping[PositionKey, UnrealizedPnl],  # from compute_unrealized_pnl at the same T
) -> dict[str, WalletTotals]:
    """Return every wallet's totals as of T, keyed by proxy wallet address."""
    missing = (set(positions) - set(realized)) | (set(positions) - set(unrealized))  # every position needs both results
    if missing:  # a position without both results cannot be totalled
        raise ValueError(f"positions without realized and unrealized PNL: {sorted(missing)}")  # bad call, stop
    keys_by_wallet: dict[str, list[PositionKey]] = {}  # wallet to its positions
    for key, position in positions.items():  # group positions by wallet
        keys_by_wallet.setdefault(position.wallet, []).append(key)  # FR-14: all of the wallet's positions
    totals: dict[str, WalletTotals] = {}  # results
    for wallet, keys in keys_by_wallet.items():  # one total per wallet
        keys = sorted(keys)  # stable order so reruns match (NFR-1)
        incomplete_keys = tuple(key for key in keys if positions[key].incomplete)  # FR-15: positions incomplete under FR-5
        totals[wallet] = WalletTotals(  # build the record
            wallet=wallet,  # proxy wallet address
            realized_pnl=sum((realized[key].total for key in keys), zero),  # FR-14: sum of realized
            unrealized_pnl=sum((unrealized[key].total for key in keys), zero),  # FR-14: sum of unrealized
            incomplete=bool(incomplete_keys),  # FR-15: any incomplete position flags the wallet
            positions=tuple(keys),  # what was totalled
            incomplete_positions=incomplete_keys,  # why the flag is set
        )  # end of the record
    return totals  # totals for ranking (#116) and the dashboard
