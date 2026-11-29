"""Demo wallets for the leaderboard: the ranking spec's worked example (#126).

Source: docs/specs/trader-ranking.md, "Worked example, computed by hand". The
markets, trades, amount spent, total PNL and ROI of wallets X, Y, Z, W and V
are the spec's numbers. Made up for the demo, not in the spec: the first trade
dates, the as of time, and the split of total PNL into realized and unrealized
(all realized, which matches wallet W's split in the position spec's example,
where nothing is unrealized once M1 has resolved). This file is demo data, not
SonarX data.

Window (#127): the spec computes these figures over its 12 month window, which
is not one of the leaderboard's windows. Every demo wallet's first trade is
after 2025-04-01, inside the 12 months before the as of time, so the wallets
have no trades before the window and their 12 month figures are also their
all-time figures. The demo therefore files them under the all-time window and
has no result sets for 7d, 30d or 90d.

Win rate (#35): only wallet W has one in the specs. trader-ranking.md's
"Metrics for wallet W" gives 50% (A wins, B loses, 1 of 2) with M1 resolved,
which is the case the demo's W figures (total PNL -6.00, ROI -5%) come from.
The spec gives no win rate for X, Y, Z or V, so the page shows theirs as empty.
"""
from __future__ import annotations  # allow modern type hints

from datetime import datetime, timezone  # timestamps with a time zone
from decimal import Decimal  # exact numbers (NFR-4)

from services.pnl_ranking import RankingConfig, WalletRanking  # the record and thresholds

# The starting thresholds in docs/specs/trader-ranking.md ("Minimum activity thresholds").
spec_config = RankingConfig(
    min_distinct_markets=10,
    min_trades=30,
    min_total_spent=Decimal("1000"),
    top_n=100,
)

# Shown under the table so nobody mistakes the demo rows for SonarX data.
demo_note = "Demo data: the five wallets in the ranking spec's worked example, not SonarX data."

# The moment the demo rankings describe (made up).
demo_as_of = datetime(2026, 4, 1, tzinfo=timezone.utc)

# The window the demo rankings cover (see the module docstring).
demo_window = "all"

# Win rates the specs give (see the module docstring); every other wallet's is empty.
demo_win_rates = {"W": Decimal("0.5")}


def _wallet(
    name: str,
    markets: int,
    trades: int,
    spent: str,
    pnl: str,
    roi: str,
    first_trade: datetime,
    realized: str | None = None,
    unrealized: str = "0",
    incomplete: bool = False,
) -> WalletRanking:
    """Build one wallet row from strings so the numbers stay exact decimals."""
    return WalletRanking(
        wallet=name,
        total_pnl=Decimal(pnl),
        total_spent=Decimal(spent),
        roi=Decimal(roi),
        first_trade=first_trade,
        distinct_markets=markets,
        trade_count=trades,
        incomplete=incomplete,
        realized_pnl=Decimal(realized if realized is not None else pnl),
        unrealized_pnl=Decimal(unrealized),
    )


def spec_example_wallets() -> list[WalletRanking]:
    """Return wallets X, Y, Z, W and V as in the ranking spec's worked example."""
    return [
        _wallet("X", 12, 40, "5000.00", "1000.00", "0.2", datetime(2025, 5, 3, tzinfo=timezone.utc)),
        _wallet("Y", 15, 60, "2000.00", "1000.00", "0.5", datetime(2025, 6, 9, tzinfo=timezone.utc)),
        _wallet("Z", 3, 8, "400.00", "900.00", "2.25", datetime(2025, 9, 14, tzinfo=timezone.utc)),
        _wallet("W", 2, 4, "120.00", "-6.00", "-0.05", datetime(2026, 1, 10, tzinfo=timezone.utc)),
        _wallet("V", 20, 100, "8000.00", "-200.00", "-0.025", datetime(2025, 4, 20, tzinfo=timezone.utc)),
    ]
