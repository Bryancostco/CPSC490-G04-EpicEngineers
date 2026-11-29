"""Stored position rows for the wallet lookup page (#128).

Dashboard spec FR-12 and FR-13: the wallet lookup page lists a wallet's open
and closed positions separately; an open position shows its mark price and
unrealized PNL, a closed one its realized PNL. NFR-2: the page reads rows built
ahead of time and never recomputes PNL. This module is that "ahead of time"
step: it turns the pipeline's positions, statuses and PNL (#108 to #111) into
plain rows, grouped by wallet. docs/design/data-model.md plans the same data as
its POSITION table; storing these rows in the SQLite file (#130, #131) is a
later step and does not change the page.
"""
from __future__ import annotations  # allow modern type hints

from collections.abc import Mapping  # results from earlier steps
from dataclasses import dataclass  # a plain record for one position
from datetime import datetime  # resolution time
from decimal import Decimal  # exact shares, prices and PNL (NFR-4)

from services.positions import Position, PositionKey, zero  # positions built in #108
from services.realized_pnl import RealizedPnl  # realized PNL from #110
from services.resolutions import PositionStatus, open_status  # statuses set in #109
from services.unrealized_pnl import UnrealizedPnl  # unrealized PNL from #111


@dataclass(frozen=True)
class PositionRow:
    """One position as the wallet lookup page shows it, as of T."""

    wallet: str  # proxy wallet address
    market: str  # market id
    outcome_token: str  # outcome token id
    is_open: bool  # open or closed as of T (position spec FR-8 to FR-10)
    shares_held: Decimal  # shares left in the lots at T; zero when sold out
    mark_price: Decimal | None  # latest price used for unrealized PNL; None when closed (FR-13)
    realized_pnl: Decimal  # from sales, plus the payout if the market resolved
    unrealized_pnl: Decimal  # zero when closed
    incomplete: bool  # sold shares it never bought inside the window (position spec FR-5)
    resolved_at: datetime | None  # when the market resolved, if it has by T


def build_position_rows(
    positions: Mapping[PositionKey, Position],  # positions from build_positions at T
    statuses: Mapping[PositionKey, PositionStatus],  # statuses from set_status at the same T
    realized: Mapping[PositionKey, RealizedPnl],  # realized PNL from compute_realized_pnl at the same T
    unrealized: Mapping[PositionKey, UnrealizedPnl],  # unrealized PNL from compute_unrealized_pnl at the same T
    latest_prices: Mapping[str, Decimal],  # outcome token to the latest price at or before T
) -> dict[str, tuple[PositionRow, ...]]:
    """Return every wallet's position rows, keyed by wallet, each wallet's rows sorted by market and token."""
    missing = set(positions) - set(statuses)  # every position needs its status ...
    missing |= set(positions) - set(realized)  # ... its realized PNL ...
    missing |= set(positions) - set(unrealized)  # ... and its unrealized PNL
    if missing:  # a row without its results would show made up numbers
        raise ValueError(f"positions without a status and PNL: {sorted(missing)}")
    rows: dict[str, list[PositionRow]] = {}
    for key in sorted(positions):  # sorted so reruns give the same order (NFR-1)
        position, status = positions[key], statuses[key]
        is_open = status.status == open_status
        rows.setdefault(position.wallet, []).append(
            PositionRow(
                wallet=position.wallet,
                market=position.market,
                outcome_token=position.outcome_token,
                is_open=is_open,
                shares_held=sum((lot.shares for lot in position.lots), zero),
                mark_price=latest_prices.get(position.outcome_token) if is_open else None,
                realized_pnl=realized[key].total,
                unrealized_pnl=unrealized[key].total,
                incomplete=position.incomplete,
                resolved_at=status.resolution.resolved_at if status.resolution is not None else None,
            )
        )
    return {wallet: tuple(wallet_rows) for wallet, wallet_rows in rows.items()}
