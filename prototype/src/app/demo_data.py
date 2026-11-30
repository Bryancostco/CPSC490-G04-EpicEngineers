"""Demo wallets for the dashboard: the ranking spec's worked example (#126, #128).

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

Addresses (#128): the specs name the wallets X, Y, Z, W and V, which are not
wallet addresses, and the lookup page's search accepts only real ones (0x and
40 hexadecimal characters, dashboard spec FR-10). Each demo wallet gets a made
up address of one repeated digit, chosen so V < W < X < Y < Z still holds.
They are obviously not real wallets.

Positions (#128): only wallet W's positions are in a spec. They come from the
position spec's worked example (tests/fixtures/pnl_worked_example.json, case
m1_resolved), run through the pipeline: A (M1 YES) and B (M2 NO), both closed,
realized 44.00 and -50.00, which add up to W's -6.00 above. The spec gives no
positions for X, Y, Z or V, so their lookup pages say none are stored.

Behavior (#129): W's trading behavior is computed from the same positions,
with the categories the ranking spec's "Metrics for wallet W" adds (M1
Politics, M2 Crypto; made up in the spec). The other wallets have none.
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

# Made up wallet addresses for the spec's named wallets (see the module docstring).
demo_address = {name: "0x" + digit * 40 for name, digit in (("V", "1"), ("W", "2"), ("X", "3"), ("Y", "4"), ("Z", "5"))}

# Win rates the specs give (see the module docstring); every other wallet's is empty.
demo_win_rates = {demo_address["W"]: Decimal("0.5")}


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
        wallet=demo_address[name],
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


# Market categories the ranking spec's "Metrics for wallet W" adds for its example (made up there).
demo_market_categories = {"M1": "Politics", "M2": "Crypto"}


def _demo_pipeline_w():
    """Run the pipeline once on the position spec's worked example (M1 resolved), filed under W's address."""
    from dataclasses import replace  # relabel the fixture's wallet

    from app.run_pipeline import load_worked_example  # the fixture, read the way the pipeline reads it
    from services.positions import build_positions  # #108
    from services.realized_pnl import compute_realized_pnl  # #110
    from services.resolutions import set_status  # #109
    from services.unrealized_pnl import compute_unrealized_pnl  # #111

    trades, resolutions, _, prices = load_worked_example("m1_resolved")  # the case W's figures come from
    trades = [replace(trade, wallet=demo_address["W"]) for trade in trades]  # the fixture's wallet is W
    positions = build_positions(trades, as_of=demo_as_of)  # T = 2026-04-01, as in the ranking spec's example
    statuses = set_status(positions, resolutions, demo_as_of)
    realized = compute_realized_pnl(positions, statuses)
    unrealized = compute_unrealized_pnl(positions, statuses, prices)
    return positions, statuses, realized, unrealized, prices


def demo_positions() -> dict[str, tuple]:
    """Return wallet W's positions from the position spec's worked example, filed under W's demo address."""
    from services.wallet_positions import build_position_rows  # #128

    return build_position_rows(*_demo_pipeline_w())


def demo_behavior() -> dict:
    """Return wallet W's trading behavior, computed from the same worked example (#129).

    Expected, from trader-ranking.md "Metrics for wallet W": win rate 50%,
    average entry price 0.3429, Politics 58.3% of spend with PNL 44.00 and
    Crypto 41.7% with -50.00, primary Politics, holding period mean and
    median 35 days, no open or incomplete positions.
    """
    from services.entry_categories import compute_entry_and_categories  # #119
    from services.trading_metrics import compute_trading_metrics  # #118
    from services.wallet_behavior import build_wallet_behavior  # #129

    positions, statuses, realized, unrealized, _ = _demo_pipeline_w()
    return build_wallet_behavior(
        compute_trading_metrics(positions, statuses, realized, demo_as_of),
        compute_entry_and_categories(positions, realized, unrealized, demo_market_categories),
    )


def spec_example_wallets() -> list[WalletRanking]:
    """Return wallets X, Y, Z, W and V as in the ranking spec's worked example, under their demo addresses."""
    return [
        _wallet("X", 12, 40, "5000.00", "1000.00", "0.2", datetime(2025, 5, 3, tzinfo=timezone.utc)),
        _wallet("Y", 15, 60, "2000.00", "1000.00", "0.5", datetime(2025, 6, 9, tzinfo=timezone.utc)),
        _wallet("Z", 3, 8, "400.00", "900.00", "2.25", datetime(2025, 9, 14, tzinfo=timezone.utc)),
        _wallet("W", 2, 4, "120.00", "-6.00", "-0.05", datetime(2026, 1, 10, tzinfo=timezone.utc)),
        _wallet("V", 20, 100, "8000.00", "-200.00", "-0.025", datetime(2025, 4, 20, tzinfo=timezone.utc)),
    ]


# --- The synthetic demo dataset (#196) for the running dashboard ---------------

# How far back each leaderboard window reaches from T (dashboard-questions.md §4 item 4).
# "all" takes every trade in the data; the demo dataset itself starts 365 days before T.
window_days = {"7d": 7, "30d": 30, "90d": 90, "all": None}

# Shown under the tables when the dashboard runs on the synthetic dataset.
dataset_note = (
    "Demo data: the synthetic dataset from tests/fixtures/make_demo_dataset.py (#196). "
    "Every wallet, market and trade is invented; it is not Polymarket or SonarX data."
)


def demo_dataset_results() -> dict:
    """Return one precomputed result set per window from the synthetic demo dataset (#196).

    For each window, the trades inside it (block time at or after T minus the
    window's days; every trade for "all") go through the same pipeline steps
    as a real run: positions (#108), statuses (#109), realized and unrealized
    PNL (#110, #111), wallet totals and both rankings (#116, #117), win rate
    and the other behavior metrics (#118, #119), and position rows (#128).
    This is the same window rule the ranking spec uses for its 12 month
    window, applied to each window length; the pages only read the results
    (dashboard spec NFR-2).
    """
    import json  # the dataset's market categories
    from datetime import timedelta  # window starts

    from app.run_pipeline import demo_dataset_path, load_demo_dataset, spec_config as run_config
    from services.entry_categories import compute_entry_and_categories
    from services.leaderboard_results import build_leaderboard_results
    from services.pnl_ranking import build_wallet_summaries
    from services.positions import build_positions
    from services.realized_pnl import compute_realized_pnl
    from services.resolutions import set_status
    from services.trading_metrics import compute_trading_metrics
    from services.unrealized_pnl import compute_unrealized_pnl
    from services.wallet_behavior import build_wallet_behavior
    from services.wallet_positions import build_position_rows

    trades, resolutions, as_of, prices = load_demo_dataset()  # the same conversion a SonarX run uses (#179)
    categories = json.loads(demo_dataset_path.read_text(encoding="utf-8"))["market_categories"]  # made up labels
    results = {}
    for window, days in window_days.items():
        start = as_of - timedelta(days=days) if days is not None else None
        in_window = [trade for trade in trades if start is None or trade.block_time >= start]
        positions = build_positions(in_window, as_of=as_of)
        statuses = set_status(positions, resolutions, as_of)
        realized = compute_realized_pnl(positions, statuses)
        unrealized = compute_unrealized_pnl(positions, statuses, prices)
        wallets = build_wallet_summaries(
            in_window,
            realized_pnl={key: r.total for key, r in realized.items()},
            unrealized_pnl={key: u.total for key, u in unrealized.items()},
            positions=positions,
            as_of=as_of,
        )
        trading = compute_trading_metrics(positions, statuses, realized, as_of)
        behavior = build_wallet_behavior(trading, compute_entry_and_categories(positions, realized, unrealized, categories))
        results[window] = build_leaderboard_results(
            wallets,
            run_config,  # the specification's starting thresholds, as the run command uses
            as_of,
            window,
            {wallet: record.win_rate for wallet, record in behavior.items()},
            build_position_rows(positions, statuses, realized, unrealized, prices),
            behavior,
        )
    return results
