
from dataclasses import dataclass, replace
from datetime import datetime
from decimal import Decimal, ROUND_HALF_UP
from typing import Mapping, Optional

from services.positions import (
    Trade,
    Position,
    PositionKey,
    build_positions,
)
from services.resolutions import (
    PositionStatus,
    open_status,
)


ZERO = Decimal("0")
CENT = Decimal("0.01")
ROI_PRECISION = Decimal("0.0001")


@dataclass
class RankingConfig:
    min_distinct_markets: int = 5
    min_trades: int = 10
    min_total_spent: Decimal = Decimal("100")
    top_n: int = 100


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
    """Calculate realized PNL from FIFO sales and resolved positions."""

    results = {}

    for key, position in positions.items():
        pnl = ZERO

        # Realized PNL from completed sales.
        for match in position.sale_matches:
            pnl += match.shares * (
                match.sale_price - match.lot_price
            )

        # Realized PNL from remaining shares at resolution.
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
    """Calculate unrealized PNL for unresolved open positions."""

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


def build_wallet_summaries(
    trades: list[Trade],
    realized_pnl: Optional[Mapping[PositionKey, Decimal]] = None,
    unrealized_pnl: Optional[Mapping[PositionKey, Decimal]] = None,
    positions: Optional[Mapping[PositionKey, Position]] = None,
    as_of: Optional[datetime] = None,
) -> list[WalletRanking]:
    """
    Aggregate trade activity and PNL into wallet summaries.

    Spent is calculated from buy trades only.
    ROI is None when total spent is zero.
    A wallet is incomplete if any of its positions is incomplete.
    """

    realized_pnl = realized_pnl or {}
    unrealized_pnl = unrealized_pnl or {}

    # Filter trades when an as-of timestamp is supplied.
    if as_of is not None:
        trades = [
            trade for trade in trades
            if trade.block_time <= as_of
        ]

    # Build positions automatically if not provided.
    if positions is None:
        positions = build_positions(trades)

    # Group trades by wallet.
    wallet_trades = {}

    for trade in trades:
        wallet_trades.setdefault(
            trade.wallet, []
        ).append(trade)

    # Group positions by wallet.
    wallet_positions = {}

    for key, position in positions.items():
        wallet_positions.setdefault(
            key[0], []
        ).append(position)

    summaries = []

    for wallet, wallet_trade_list in wallet_trades.items():

        # Aggregate realized PNL.
        realized = sum(
            (
                pnl
                for key, pnl in realized_pnl.items()
                if key[0] == wallet
            ),
            ZERO,
        )

        # Aggregate unrealized PNL.
        unrealized = sum(
            (
                pnl
                for key, pnl in unrealized_pnl.items()
                if key[0] == wallet
            ),
            ZERO,
        )

        total_pnl = realized + unrealized

        # Calculate total amount spent on buy trades.
        total_spent = sum(
            (
                trade.shares * trade.price
                for trade in wallet_trade_list
                if trade.side.lower() == "buy"
            ),
            ZERO,
        )

        # Calculate ROI.
        roi = (
            total_pnl / total_spent
            if total_spent > ZERO
            else None
        )

        # First trade timestamp.
        first_trade = min(
            trade.block_time
            for trade in wallet_trade_list
        )

        # Number of distinct markets.
        distinct_markets = len({
            trade.market
            for trade in wallet_trade_list
        })

        # Wallet is incomplete if any position is incomplete.
        incomplete = any(
            position.incomplete
            for position in wallet_positions.get(wallet, [])
        )

        summaries.append(
            WalletRanking(
                wallet=wallet,
                total_pnl=total_pnl,
                total_spent=total_spent,
                roi=roi,
                first_trade=first_trade,
                distinct_markets=distinct_markets,
                trade_count=len(wallet_trade_list),
                incomplete=incomplete,
                realized_pnl=realized,
                unrealized_pnl=unrealized,
            )
        )

    return summaries


def build_pnl_rankings(
    rankings: list[WalletRanking],
    config: RankingConfig = RankingConfig(),
) -> list[WalletRanking]:
    """
    Build PNL ranking.

    Sort order:
    1. Total PNL descending (rounded to cents).
    2. ROI descending.
    3. Total spent descending.
    4. First trade ascending.
    5. Wallet address ascending.
    """

    def sort_key(wallet: WalletRanking):

        pnl_rounded = wallet.total_pnl.quantize(
            CENT,
            rounding=ROUND_HALF_UP,
        )

        roi = (
            wallet.roi
            if wallet.roi is not None
            else Decimal("-Infinity")
        )

        return (
            -pnl_rounded,
            -roi,
            -wallet.total_spent,
            wallet.first_trade,
            wallet.wallet.lower(),
        )

    sorted_wallets = sorted(
        rankings,
        key=sort_key,
    )

    result = [
        replace(wallet, rank=index)
        for index, wallet in enumerate(
            sorted_wallets[:config.top_n],
            start=1,
        )
    ]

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

    eligible = [
        wallet for wallet in rankings
        if (
            wallet.distinct_markets >= config.min_distinct_markets
            and wallet.trade_count >= config.min_trades
            and wallet.total_spent >= config.min_total_spent
            and wallet.roi is not None
        )
    ]

    def sort_key(wallet: WalletRanking):

        roi_rounded = wallet.roi.quantize(
            ROI_PRECISION,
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
    """Print ranking thresholds and top N."""

    print(
        f"{ranking_type} ranking configuration: "
        f"min_distinct_markets={config.min_distinct_markets}, "
        f"min_trades={config.min_trades}, "
        f"min_total_spent={config.min_total_spent}, "
        f"top_n={config.top_n}"
    )


def build_wallet_rankings(
    trades: list[Trade],
    realized_pnl: Optional[Mapping[PositionKey, Decimal]] = None,
    unrealized_pnl: Optional[Mapping[PositionKey, Decimal]] = None,
    as_of: Optional[datetime] = None,
    positions: Optional[Mapping[PositionKey, Position]] = None,
    config: RankingConfig = RankingConfig(),
) -> list[WalletRanking]:
    """
    Backwards-compatible PNL ranking entry point.

    Builds wallet summaries and returns PNL rankings.
    """

    summaries = build_wallet_summaries(
        trades=trades,
        realized_pnl=realized_pnl,
        unrealized_pnl=unrealized_pnl,
        positions=positions,
        as_of=as_of,
    )

    return build_pnl_rankings(
        summaries,
        config,
    )
