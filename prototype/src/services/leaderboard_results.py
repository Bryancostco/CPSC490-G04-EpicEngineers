"""Precomputed leaderboard results that the dashboard reads (#126, #127).

Dashboard spec NFR-2: pages read rankings that were computed ahead of time and
never recompute PNL or rankings when a page is requested. This module is the
"ahead of time" step: it builds the two rankings once, and the page code only
reads them. Reading the same results back from the SQLite file (#130, #131) is
a later swap of where this object comes from; the page does not change.

Each result set belongs to one time window. The windows a client can choose
are the ones the approved question list settled (docs/specs/dashboard-questions.md
§4 item 4): 7d, 30d, 90d and all-time, with no custom range.
"""
from __future__ import annotations  # allow modern type hints

from dataclasses import dataclass  # a plain record for the stored results
from datetime import datetime  # the as of time T

from services.pnl_ranking import (  # the ranking rules from docs/specs/trader-ranking.md
    RankingConfig,
    WalletRanking,
    build_pnl_rankings,
    build_roi_rankings,
)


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


@dataclass(frozen=True)
class LeaderboardResults:
    """Both rankings for one window plus what they were run with (dashboard spec FR-3)."""

    as_of: datetime  # the as of time T the rankings describe
    window: str  # the key of the window the rankings cover, one of WINDOW_KEYS
    config: RankingConfig  # thresholds and ranking size N the rankings used
    pnl_ranking: tuple[WalletRanking, ...]  # all wallets, highest total PNL first (FR-4)
    roi_ranking: tuple[WalletRanking, ...]  # eligible wallets only, highest ROI first (FR-5)


def build_leaderboard_results(
    wallets: list[WalletRanking],
    config: RankingConfig,
    as_of: datetime,
    window: str,
) -> LeaderboardResults:
    """Run both rankings once for one window and keep the results for the pages to read.

    The wallets must already hold their figures for that window; this step ranks
    them and does not filter trades by time.
    """
    if window not in WINDOW_KEYS:  # a result set must name one of the approved windows
        raise ValueError(f"window must be one of {', '.join(WINDOW_KEYS)}, got {window!r}")
    return LeaderboardResults(  # freeze the results so a request cannot change them
        as_of=as_of,
        window=window,
        config=config,
        pnl_ranking=tuple(build_pnl_rankings(wallets, config)),  # trader-ranking.md FR-4, FR-5
        roi_ranking=tuple(build_roi_rankings(wallets, config)),  # trader-ranking.md FR-6 to FR-8
    )
