from dataclasses import dataclass, replace
from datetime import datetime
from decimal import Decimal, ROUND_HALF_UP
from typing import Optional, Mapping

from services.positions import (
    Trade,
    Position,
    PositionKey,
)
from services.resolutions import (
    PositionStatus,
    open_status,
)


ZERO = Decimal("0")


@dataclass
class WalletRanking:
    wallet: str
    total_pnl: Decimal
    total_spent: Decimal
    roi: Optional[Decimal]
    first_trade: datetime
    distinct_markets: int = 0
    trade_count: int = 0
    incomplete: bool = False
    rank: int = 0
    realized_pnl: Decimal = ZERO
    unrealized_pnl: Decimal = ZERO


def calculate_realized_pnl(
    positions: Mapping[PositionKey, Position],
    statuses: Mapping[PositionKey, PositionStatus],
) -> dict[PositionKey, Decimal]:
    """Calculate realized PNL from FIFO sales and resolved remaining lots."""

    results = {}

    for key, position in positions.items():
        pnl = ZERO

        # PNL from completed sales.
        for match in position.sale_matches:
            pnl += match.shares * (
                match.sale_price - match.lot_price
            )

        # PNL from remaining shares settled at market resolution.
        status = statuses[key]

        if status.resolution is not None:
            payout = status.resolution.payout_per_share.get(
                position.outcome_token,
                ZERO,
            )

            for lot in position.lots:
                pnl += lot.shares * (payout - lot.price)

        results[key] = pnl

    return results


def calculate_unrealized_pnl(
    positions: Mapping[PositionKey, Position],
    statuses: Mapping[PositionKey, PositionStatus],
    mark_prices: Mapping[PositionKey, Decimal],
) -> dict[PositionKey, Decimal]:
    """Calculate unrealized PNL for unresolved positions."""

    results = {}

    for key, position in positions.items():
        if statuses[key].status != open_status:
            results[key] = ZERO
            continue

        if key not in mark_prices:
            raise ValueError(
                f"Missing mark price for open position: {key}"
            )

        mark_price = mark_prices[key]

        if not ZERO <= mark_price <= Decimal("1"):
            raise ValueError(
                f"Invalid mark price for {key}: {mark_price}"
            )

        pnl = ZERO

        for lot in position.lots:
            pnl += lot.shares * (
                mark_price - lot.price
            )

        results[key] = pnl

    return results


def build_wallet_rankings(
    trades,
    realized_pnl=None,
    unrealized_pnl=None,
    as_of=None,
):
    realized_pnl = realized_pnl or {}
    unrealized_pnl = unrealized_pnl or {}
    if as_of is not None:
        trades = [
            trade for trade in trades
            if trade.block_time <= as_of
        ]

    wallet_trades = {}

    for trade in trades:
        wallet_trades.setdefault(
            trade.wallet, []
        ).append(trade)

    rankings = []

    for wallet, wallet_trade_list in wallet_trades.items():

        realized = sum(
            (
                pnl
                for key, pnl in realized_pnl.items()
                if key[0] == wallet
            ),
            ZERO,
        )

        unrealized = sum(
            (
                pnl
                for key, pnl in unrealized_pnl.items()
                if key[0] == wallet
            ),
            ZERO,
        )

        total_pnl = realized + unrealized

        total_spent = sum(
            (
                trade.shares * trade.price
                for trade in wallet_trade_list
                if trade.side.lower() == "buy"
            ),
            ZERO,
        )

        roi = (
            total_pnl / total_spent
            if total_spent > ZERO
            else None
        )

        first_trade = min(
            trade.block_time
            for trade in wallet_trade_list
        )

        rankings.append(
            WalletRanking(
                wallet=wallet,
                total_pnl=total_pnl,
                total_spent=total_spent,
                roi=roi,
                first_trade=first_trade,
                realized_pnl=realized,
                unrealized_pnl=unrealized,
            )
        )

    def sort_key(wallet):

        pnl_rounded = wallet.total_pnl.quantize(
            Decimal("0.01"),
            rounding=ROUND_HALF_UP,
        )

        roi_rounded = (
            wallet.roi.quantize(
                Decimal("0.0001"),
                rounding=ROUND_HALF_UP,
            )
            if wallet.roi is not None
            else None
        )

        return (
            -pnl_to_cent,
            -(
                wallet.roi
                if wallet.roi is not None
                else Decimal("-Infinity")
            ),
            -wallet.total_spent,
            wallet.first_trade,
            wallet.wallet.lower(),
        )

    sorted_wallets = sorted(rankings, key=sort_key)

    for index, wallet in enumerate(rankings, start=1):
        wallet.rank = index

    print_ranking_config("PNL", config)

    return result


def build_roi_rankings(
    rankings: list[WalletRanking],
    config: RankingConfig = RankingConfig(),
) -> list[WalletRanking]:
    """
    Build ROI ranking.

    FR-6: Filter minimum activity thresholds.
    FR-7: Sort by ROI descending.
    FR-8: Resolve ROI ties.
    FR-9: Return top N.
    FR-10: Preserve incomplete flags.
    """

    # FR-6: Apply all three minimum thresholds.
    eligible = [
        wallet for wallet in rankings
        if (
            wallet.distinct_markets >= config.min_distinct_markets
            and wallet.trade_count >= config.min_trades
            and wallet.total_spent >= config.min_total_spent
            and wallet.roi is not None
        )
    ]

    # FR-7 and FR-8.
    def sort_key(wallet):

        roi_rounded = wallet.roi.quantize(
            Decimal("0.0001"),
            rounding=ROUND_HALF_UP,
        )

        return (
            -roi_rounded,
            -wallet.total_pnl,
            -wallet.total_spent,
            wallet.first_trade,
            wallet.wallet.lower(),
        )

    eligible.sort(key=sort_key)

    # FR-9: Return top N with independent ranks.
    result = [
        replace(wallet, rank=index)
        for index, wallet in enumerate(
            eligible[:config.top_n],
            start=1,
        )
    ]

    print_ranking_config("ROI", config)

    return result


def print_ranking_config(
    ranking_type: str,
    config: RankingConfig,
) -> None:
    """FR-9: Print ranking thresholds and N."""

    print(
        f"{ranking_type} ranking configuration: "
        f"min_distinct_markets={config.min_distinct_markets}, "
        f"min_trades={config.min_trades}, "
        f"min_total_spent={config.min_total_spent}, "
        f"top_n={config.top_n}"
    )


def build_wallet_rankings(
    trades: list[Trade],
    unrealized_pnl: dict = None,
    as_of: datetime = None,
    config: RankingConfig = RankingConfig(),
) -> list[WalletRanking]:
    """
    Backwards-compatible PNL ranking entry point.

    Existing callers can continue using build_wallet_rankings().
    """

    summaries = build_wallet_summaries(
        trades,
        unrealized_pnl=unrealized_pnl,
        as_of=as_of,
    )

    return build_pnl_rankings(summaries, config)