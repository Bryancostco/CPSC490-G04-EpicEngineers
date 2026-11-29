"""Precomputed leaderboard results that the dashboard reads (#126, #127, #35).

Dashboard spec NFR-2: pages read rankings that were computed ahead of time and
never recompute PNL or rankings when a page is requested. This module is the
"ahead of time" step: it builds the two rankings once, and the page code only
reads them. Reading the same results back from the SQLite file (#130, #131) is
a later swap of where this object comes from; the page does not change.

Each result set belongs to one time window. The windows a client can choose
are the ones the approved question list settled (docs/specs/dashboard-questions.md
§4 item 4): 7d, 30d, 90d and all-time, with no custom range.

Every column the page can sort by has its ordering built here, once, so a
page request only picks one (#35). Total PNL and ROI are the two rankings
in docs/specs/trader-ranking.md; the other columns reorder the PNL ranking's
wallets for display and do not change anyone's rank.
"""
from __future__ import annotations  # allow modern type hints

from collections.abc import Mapping  # win rates per wallet, orderings per column
from dataclasses import dataclass  # a plain record for the stored results
from datetime import datetime  # the as of time T
from decimal import Decimal  # exact win rates (NFR-4)
from types import MappingProxyType  # read only views, so a request cannot change stored results

from services.pnl_ranking import (  # the ranking rules from docs/specs/trader-ranking.md
    RankingConfig,
    WalletRanking,
    build_pnl_rankings,
    build_roi_rankings,
)
from services.wallet_behavior import WalletBehavior  # stored behavior for the wallet lookup page (#129)
from services.wallet_positions import PositionRow  # stored rows for the wallet lookup page (#128)


@dataclass(frozen=True)
class Window:
    """A time window a client can pick on the leaderboard."""

    key: str  # the value in the page address, such as ?window=30d
    label: str  # the text on the window control
    description: str  # how the page states the window the ranking was run with (FR-3)


# dashboard-questions.md §4 item 4: "7d, 30d, 90d, and all-time. A custom range ... is not included."
WINDOWS = (
    Window("7d", "7 days", "the 7 days ending at the as of time"),
    Window("30d", "30 days", "the 30 days ending at the as of time"),
    Window("90d", "90 days", "the 90 days ending at the as of time"),
    Window("all", "All time", "all trades up to the as of time"),
)
WINDOW_KEYS = tuple(window.key for window in WINDOWS)  # anything else is rejected
WINDOWS_BY_KEY = {window.key: window for window in WINDOWS}  # look up a window by its key


# The columns the page can sort by (#35: "When the user picks a column, the system
# shall sort the list by that column"). The rank column sorts the same as total PNL.
SORT_TOTAL_PNL = "total_pnl"  # the PNL ranking (trader-ranking.md FR-4, FR-5)
SORT_ROI = "roi"  # the ROI ranking, eligible wallets only (FR-6 to FR-8)
SORT_KEYS = (SORT_TOTAL_PNL, SORT_ROI, "realized_pnl", "unrealized_pnl", "win_rate", "wallet")
_HIGHEST_FIRST = ("realized_pnl", "unrealized_pnl", "win_rate")  # reorder the PNL ranking's wallets


@dataclass(frozen=True)
class LeaderboardResults:
    """Both rankings for one window plus what they were run with (dashboard spec FR-3)."""

    as_of: datetime  # the as of time T the rankings describe
    window: str  # the key of the window the rankings cover, one of WINDOW_KEYS
    config: RankingConfig  # thresholds and ranking size N the rankings used
    pnl_ranking: tuple[WalletRanking, ...]  # all wallets, highest total PNL first (FR-4)
    roi_ranking: tuple[WalletRanking, ...]  # eligible wallets only, highest ROI first (FR-5)
    win_rates: Mapping[str, Decimal | None]  # wallet to win rate (trader-ranking FR-12); None is empty
    orderings: Mapping[str, tuple[WalletRanking, ...]]  # one row order per sort key, built ahead of time
    positions: Mapping[str, tuple[PositionRow, ...]]  # wallet to its position rows (#128); may be missing
    behavior: Mapping[str, WalletBehavior]  # wallet to its trading behavior (#129); may be missing

    def behavior_for(self, wallet: str) -> WalletBehavior | None:
        """Return the wallet's stored trading behavior, or None when none was stored for it."""
        return self.behavior.get(wallet)

    def positions_for(self, wallet: str) -> tuple[PositionRow, ...] | None:
        """Return the wallet's stored position rows, or None when none were stored for it."""
        return self.positions.get(wallet)

    def win_rate(self, wallet: str) -> Decimal | None:
        """Return the wallet's stored win rate, or None when it has none (FR-18: empty, never zero)."""
        return self.win_rates.get(wallet)

    def pnl_row(self, wallet: str) -> WalletRanking | None:
        """Return the wallet's stored row in the PNL ranking, or None if it is not in it."""
        return next((row for row in self.pnl_ranking if row.wallet == wallet), None)

    def roi_row(self, wallet: str) -> WalletRanking | None:
        """Return the wallet's stored row in the ROI ranking, or None if it is not eligible or not in the top N."""
        return next((row for row in self.roi_ranking if row.wallet == wallet), None)


def _highest_first(rows: tuple[WalletRanking, ...], value) -> tuple[WalletRanking, ...]:
    """Order rows by a value, highest first; empty values last; ties keep the PNL rank order."""
    return tuple(sorted(rows, key=lambda row: (value(row) is None, -(value(row) or 0), row.rank)))


def build_leaderboard_results(
    wallets: list[WalletRanking],
    config: RankingConfig,
    as_of: datetime,
    window: str,
    win_rates: Mapping[str, Decimal | None] | None = None,
    positions: Mapping[str, tuple[PositionRow, ...]] | None = None,
    behavior: Mapping[str, WalletBehavior] | None = None,
) -> LeaderboardResults:
    """Run both rankings once for one window and keep the results for the pages to read.

    The wallets must already hold their figures for that window; this step ranks
    them and does not filter trades by time. win_rates maps a wallet to its win
    rate from services.trading_metrics (#118); a wallet missing from it shows
    an empty win rate. positions maps a wallet to its rows from
    services.wallet_positions (#128), and behavior maps a wallet to its record
    from services.wallet_behavior (#129); both are shown on the wallet lookup page.
    """
    if window not in WINDOW_KEYS:  # a result set must name one of the approved windows
        raise ValueError(f"window must be one of {', '.join(WINDOW_KEYS)}, got {window!r}")
    pnl_ranking = tuple(build_pnl_rankings(wallets, config))  # trader-ranking.md FR-4, FR-5
    roi_ranking = tuple(build_roi_rankings(wallets, config))  # trader-ranking.md FR-6 to FR-8
    rates = MappingProxyType(dict(win_rates or {}))  # a private, read only copy
    orderings = {SORT_TOTAL_PNL: pnl_ranking, SORT_ROI: roi_ranking}  # the two rankings as they are
    for key in _HIGHEST_FIRST:  # the other figures reorder the PNL ranking's wallets
        if key == "win_rate":
            orderings[key] = _highest_first(pnl_ranking, lambda row: rates.get(row.wallet))
        else:
            orderings[key] = _highest_first(pnl_ranking, lambda row, key=key: getattr(row, key))
    orderings["wallet"] = tuple(sorted(pnl_ranking, key=lambda row: row.wallet))  # address, A to Z
    return LeaderboardResults(  # freeze the results so a request cannot change them
        as_of=as_of,
        window=window,
        config=config,
        pnl_ranking=pnl_ranking,
        roi_ranking=roi_ranking,
        win_rates=rates,
        orderings=MappingProxyType(orderings),
        positions=MappingProxyType(dict(positions or {})),
        behavior=MappingProxyType(dict(behavior or {})),
    )
