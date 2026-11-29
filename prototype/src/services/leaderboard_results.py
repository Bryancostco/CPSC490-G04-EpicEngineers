"""Precomputed leaderboard results that the dashboard reads (#126).

Dashboard spec NFR-2: pages read rankings that were computed ahead of time and
never recompute PNL or rankings when a page is requested. This module is the
"ahead of time" step: it builds the two rankings once, and the page code only
reads them. Reading the same results back from the SQLite file (#130, #131) is
a later swap of where this object comes from; the page does not change.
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
class LeaderboardResults:
    """Both rankings plus what they were run with (dashboard spec FR-3)."""

    as_of: datetime  # the as of time T the rankings describe
    config: RankingConfig  # thresholds and ranking size N the rankings used
    pnl_ranking: tuple[WalletRanking, ...]  # all wallets, highest total PNL first (FR-4)
    roi_ranking: tuple[WalletRanking, ...]  # eligible wallets only, highest ROI first (FR-5)


def build_leaderboard_results(
    wallets: list[WalletRanking],
    config: RankingConfig,
    as_of: datetime,
) -> LeaderboardResults:
    """Run both rankings once and keep the results for the pages to read."""
    return LeaderboardResults(  # freeze the results so a request cannot change them
        as_of=as_of,
        config=config,
        pnl_ranking=tuple(build_pnl_rankings(wallets, config)),  # trader-ranking.md FR-4, FR-5
        roi_ranking=tuple(build_roi_rankings(wallets, config)),  # trader-ranking.md FR-6 to FR-8
    )
