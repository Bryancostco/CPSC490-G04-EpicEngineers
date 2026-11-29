
from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal
from uuid import uuid4

from services.positions import Trade, build_positions
from services.resolutions import (
    Resolution,
    set_status,
    open_status,
    closed_status,
)

from services.pnl_ranking import (
    RankingConfig,
    calculate_realized_pnl,
    calculate_unrealized_pnl,
    build_wallet_summaries as build_wallet_activity_summaries,
    build_pnl_rankings,
    build_roi_rankings,
)

from database.rankings_repository import (
    publish_snapshot,
)


@dataclass
class WalletSummary:
    wallet: str
    total_positions: int
    open_positions: int
    closed_positions: int
    realized_pnl: Decimal
    unrealized_pnl: Decimal
    total_pnl: Decimal
    total_volume: Decimal
    total_spent: Decimal
    incomplete_positions: int


def build_wallet_summaries(
    trades,
    positions,
    statuses,
    rankings,
):
    """Build precomputed statistics for every wallet."""

    summaries = {}

    ranking_by_wallet = {
        ranking.wallet: ranking
        for ranking in rankings
    }

    for wallet, ranking in ranking_by_wallet.items():

        wallet_positions = [
            position
            for key, position in positions.items()
            if key[0] == wallet
        ]

        total_positions = len(wallet_positions)

        open_positions = sum(
            1
            for position in wallet_positions
            if statuses[position.key].status == open_status
        )

        closed_positions = sum(
            1
            for position in wallet_positions
            if statuses[position.key].status == closed_status
        )

        incomplete_positions = sum(
            1
            for position in wallet_positions
            if position.incomplete
        )

        wallet_trades = [
            trade
            for trade in trades
            if trade.wallet == wallet
        ]

        total_volume = sum(
            (
                trade.shares * trade.price
                for trade in wallet_trades
            ),
            Decimal("0"),
        )

        summaries[wallet] = WalletSummary(
            wallet=wallet,
            total_positions=total_positions,
            open_positions=open_positions,
            closed_positions=closed_positions,
            realized_pnl=ranking.realized_pnl,
            unrealized_pnl=ranking.unrealized_pnl,
            total_pnl=ranking.total_pnl,
            total_volume=total_volume,
            total_spent=ranking.total_spent,
            incomplete_positions=incomplete_positions,
        )

    return summaries



def precompute_leaderboard(
    trades: list[Trade],
    resolutions: list[Resolution],
    mark_prices: dict,
    as_of: datetime,
    connection,
    config: RankingConfig = RankingConfig(),
):
    """Compute and publish PNL and ROI leaderboard snapshots."""

    # 1. Build positions once.
    positions = build_positions(
        trades,
        as_of=as_of,
    )

    # 2. Match positions with resolutions.
    statuses = set_status(
        positions,
        resolutions,
        as_of,
    )

    # 3. Calculate realized PNL.
    realized_pnl = calculate_realized_pnl(
        positions,
        statuses,
    )

    # 4. Calculate unrealized PNL.
    unrealized_pnl = calculate_unrealized_pnl(
        positions,
        statuses,
        mark_prices,
    )

    # 5. Build summaries for every wallet.
    wallet_activity = build_wallet_activity_summaries(
        trades=trades,
        realized_pnl=realized_pnl,
        unrealized_pnl=unrealized_pnl,
        positions=positions,
        as_of=as_of,
    )

    # 6. Build separate precomputed leaderboards.
    pnl_rankings = build_pnl_rankings(
        wallet_activity,
        config,
    )

    roi_rankings = build_roi_rankings(
        wallet_activity,
        config,
    )

    # 7. Build summaries for every wallet, not just PNL top N.
    summaries = build_wallet_summaries(
        trades=trades,
        positions=positions,
        statuses=statuses,
        rankings=wallet_activity,
    )

    # 8. Publish both leaderboards and summaries.
    snapshot_id = str(uuid4())

    publish_snapshot(
        connection=connection,
        snapshot_id=snapshot_id,
        as_of=as_of,
        rankings=pnl_rankings,
        roi_rankings=roi_rankings,
        summaries=summaries,
    )

    return {
        "snapshot_id": snapshot_id,
        "wallet_count": len(wallet_activity),
        "pnl_ranking_count": len(pnl_rankings),
        "roi_ranking_count": len(roi_rankings),
        "position_count": len(positions),
        "as_of": as_of,
    }
