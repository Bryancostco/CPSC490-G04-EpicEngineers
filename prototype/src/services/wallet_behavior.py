"""Stored trading behavior for the wallet lookup page (#129).

Dashboard spec FR-15: the wallet lookup page shows the wallet's win rate,
average entry price, market categories traded and holding period, as
docs/specs/trader-ranking.md defines them (FR-11 to FR-18 there), including the
counts of open and incomplete positions. NFR-2: the page reads values built
ahead of time. This module is that step: it joins the two metric sets the
pipeline already computes, services.trading_metrics (#118) and
services.entry_categories (#119), into one record per wallet. It computes
nothing new. Empty values stay None, never zero (trader-ranking FR-18).
"""
from __future__ import annotations  # allow modern type hints

from collections.abc import Mapping  # results from earlier steps
from dataclasses import dataclass  # a plain record for one wallet
from decimal import Decimal  # exact values (NFR-4)

from services.entry_categories import CategoryMetrics, WalletEntryAndCategories  # FR-14, FR-15 (#119)
from services.trading_metrics import OpenPositionAge, WalletTradingMetrics  # FR-12, FR-13, FR-16, FR-17 (#118)


@dataclass(frozen=True)
class WalletBehavior:
    """One wallet's trading behavior as the lookup page shows it, as of T."""

    wallet: str  # proxy wallet address
    win_rate: Decimal | None  # FR-12; None when no closed, complete position (FR-18)
    average_entry_price: Decimal | None  # FR-14; None when there are no buys (FR-18)
    categories: tuple[CategoryMetrics, ...]  # FR-15: one row per category traded, sorted by category
    primary_category: str | None  # FR-15: largest share of amount spent; None when nothing was spent
    mean_holding_days: Decimal | None  # FR-16; None when no closed, complete position (FR-18)
    median_holding_days: Decimal | None  # FR-16; None likewise
    open_position_count: int  # FR-13
    incomplete_position_count: int  # FR-13
    open_position_ages: tuple[OpenPositionAge, ...]  # FR-17: each open position's age at T, apart from holding periods


def build_wallet_behavior(
    trading: Mapping[str, WalletTradingMetrics],  # from compute_trading_metrics at T
    entry: Mapping[str, WalletEntryAndCategories],  # from compute_entry_and_categories at the same T
) -> dict[str, WalletBehavior]:
    """Return every wallet's behavior record, keyed by wallet; both inputs must cover the same wallets."""
    if set(trading) != set(entry):  # one half missing would show a wallet with made up empties
        raise ValueError(f"trading metrics and entry metrics cover different wallets: {sorted(set(trading) ^ set(entry))}")
    return {
        wallet: WalletBehavior(
            wallet=wallet,
            win_rate=trading[wallet].win_rate,
            average_entry_price=entry[wallet].average_entry_price,
            categories=entry[wallet].categories,
            primary_category=entry[wallet].primary_category,
            mean_holding_days=trading[wallet].mean_holding_days,
            median_holding_days=trading[wallet].median_holding_days,
            open_position_count=trading[wallet].open_position_count,
            incomplete_position_count=trading[wallet].incomplete_position_count,
            open_position_ages=trading[wallet].open_position_ages,
        )
        for wallet in sorted(trading)
    }
