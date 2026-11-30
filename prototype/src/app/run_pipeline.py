"""Run the PNL pipeline end to end and print both leaderboards (#181).

Run from prototype/:
    python src/app/run_pipeline.py                         # worked example, M1 unresolved
    python src/app/run_pipeline.py --case m1_resolved      # worked example, M1 resolved
    python src/app/run_pipeline.py --live --as-of 2026-11-28T00:00:00+00:00 --latest-price TOKEN=0.55
    python src/app/run_pipeline.py --demo                  # synthetic demo dataset (#196)
    python src/app/run_pipeline.py --demo --store          # ... and publish it to prototype/results.db
    python src/app/run_pipeline.py --demo --store out.db   # ... or to another SQLite file

Steps, in the order the specs define them: trades and resolutions in,
positions and FIFO lots (#108), statuses (#109), realized PNL (#110),
unrealized PNL (#111), then the PNL and ROI rankings (#116, #117). Figures stay
Decimal and are rounded only when printed (pnl-calculation NFR-2).

With --store, the run's two leaderboards and every wallet's summary are
published as one snapshot in the SQLite results file (#177) through
database.rankings_repository.publish_snapshot, the file the results API reads.
"""
from __future__ import annotations  # allow modern type hints

import argparse  # command line options
import json  # read the worked example fixture
import sys  # exit codes and the import path
from dataclasses import dataclass, field  # the run's result record
from datetime import datetime  # the as of time
from decimal import ROUND_HALF_UP, Decimal  # exact numbers and display rounding
from pathlib import Path  # locate files relative to this script

# Make prototype/src importable when this file is run directly as a script.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # prototype/src

from database.records import rows_to_resolutions, rows_to_trades  # noqa: E402  extract rows to records (#179)
from services.pnl_ranking import (  # noqa: E402  rankings (#116, #117)
    RankingConfig,  # thresholds and N
    WalletRanking,  # one wallet's row
    build_pnl_rankings,  # PNL leaderboard
    build_roi_rankings,  # ROI leaderboard
    build_wallet_summaries,  # per wallet totals and activity counts
)
from services.positions import Position, PositionKey, Trade, build_positions  # noqa: E402  positions and FIFO lots (#108)
from services.realized_pnl import compute_realized_pnl  # noqa: E402  realized PNL (#110)
from services.resolutions import PositionStatus, Resolution, set_status  # noqa: E402  statuses (#109)
from services.unrealized_pnl import compute_unrealized_pnl  # noqa: E402  unrealized PNL (#111)

worked_example_path = Path(__file__).resolve().parents[2] / "tests" / "fixtures" / "pnl_worked_example.json"  # the spec's example
worked_example_latest_prices = {"M1_YES": "0.55"}  # spec table: "M1 unresolved, latest YES price 0.55"
demo_dataset_path = Path(__file__).resolve().parents[2] / "tests" / "fixtures" / "demo_dataset.json"  # synthetic data (#196)
spec_config = RankingConfig(  # starting thresholds from docs/specs/trader-ranking.md
    min_distinct_markets=10,  # distinct markets
    min_trades=30,  # trades
    min_total_spent=Decimal("1000"),  # total amount spent
    top_n=100,  # N
)


@dataclass(frozen=True)  # one run's outputs, kept for tests and printing
class PipelineResult:
    """Everything one run produced: the as of time, the config and both leaderboards."""

    as_of: datetime  # T
    config: RankingConfig  # thresholds and N used
    pnl_ranking: list[WalletRanking]  # top N by total PNL
    roi_ranking: list[WalletRanking]  # top N eligible wallets by ROI
    position_count: int  # positions built, for the summary line
    wallet_summaries: list[WalletRanking] = field(default_factory=list, repr=False)  # every wallet, before ranking (for --store)
    positions: dict[PositionKey, Position] = field(default_factory=dict, repr=False)  # positions at T (for --store)
    statuses: dict[PositionKey, PositionStatus] = field(default_factory=dict, repr=False)  # open or closed at T (for --store)


def parse_latest_prices(pairs: list[str]) -> dict[str, Decimal]:
    """Turn TOKEN=PRICE strings into a token to exact price map."""
    prices = {}  # result
    for pair in pairs:  # each --latest-price value
        token, separator, price = pair.partition("=")  # split on the first equals sign
        if not separator or not token or not price:  # malformed input
            raise ValueError(f"--latest-price must look like TOKEN=PRICE, got {pair!r}")  # stop loudly
        prices[token.strip()] = Decimal(price.strip())  # exact price
    return prices  # token to price


def load_worked_example(case: str) -> tuple[list[Trade], list[Resolution], datetime, dict[str, Decimal]]:
    """Return the worked example's trades, resolutions, as of time and latest prices for one case."""
    data = json.loads(worked_example_path.read_text(encoding="utf-8"))  # parse the fixture
    if case not in data["as_of"]:  # only the cases the spec defines
        raise ValueError(f"--case must be one of {sorted(data['as_of'])}, got {case!r}")  # stop loudly
    trade_rows = [{key.upper(): value for key, value in row.items()} for row in data["trades"]]  # shape like extract rows
    resolution_rows = [{key.upper(): value for key, value in row.items()} for row in data["resolutions"]]  # same for resolutions
    latest = {token: Decimal(price) for token, price in worked_example_latest_prices.items()}  # exact latest prices
    return (  # the four inputs the pipeline needs
        rows_to_trades(trade_rows),  # Trade records
        rows_to_resolutions(resolution_rows),  # Resolution records
        datetime.fromisoformat(data["as_of"][case]),  # T for this case
        latest,  # latest prices
    )  # end of the inputs


def load_demo_dataset() -> tuple[list[Trade], list[Resolution], datetime, dict[str, Decimal]]:
    """Return the synthetic demo dataset's trades, resolutions, as of time and latest prices (#196).

    The rows go through the same conversion as the extract's rows (#179), so
    the demo exercises the code a SonarX run would. The data is made up; see
    tests/fixtures/make_demo_dataset.py.
    """
    data = json.loads(demo_dataset_path.read_text(encoding="utf-8"))  # parse the fixture
    trade_rows = [{key.upper(): value for key, value in row.items()} for row in data["trades"]]  # shape like extract rows
    resolution_rows = [{key.upper(): value for key, value in row.items()} for row in data["resolutions"]]  # same for resolutions
    return (  # the four inputs the pipeline needs
        rows_to_trades(trade_rows),  # Trade records
        rows_to_resolutions(resolution_rows),  # Resolution records
        datetime.fromisoformat(data["as_of"]),  # T
        {token: Decimal(price) for token, price in data["latest_prices"].items()},  # exact latest prices
    )  # end of the inputs


def load_live(as_of: datetime) -> tuple[list[Trade], list[Resolution]]:
    """Read trades and resolutions from SonarX's Snowflake through the extract (#105) and records (#179)."""
    from config.settings import load_settings  # imported here so the default run needs no credentials
    from database.extract import extract_trades_and_resolutions  # read only queries
    from database.snowflake_client import snowflake_connection  # opens and always closes the session

    with snowflake_connection(load_settings()) as connection:  # never leave a session open
        trade_rows, resolution_rows = extract_trades_and_resolutions(connection, as_of)  # 12 month window ending at T
    return rows_to_trades(trade_rows), rows_to_resolutions(resolution_rows)  # records for the pipeline


def run_pipeline(
    trades: list[Trade],  # every trade in the window
    resolutions: list[Resolution],  # every known resolution
    as_of: datetime,  # T
    latest_prices: dict[str, Decimal],  # outcome token to latest price at or before T
    config: RankingConfig = spec_config,  # thresholds and N
) -> PipelineResult:
    """Run every step in order and return both leaderboards."""
    positions = build_positions(trades, as_of=as_of)  # positions and FIFO lots at T (#108)
    statuses = set_status(positions, resolutions, as_of)  # open or closed at T (#109)
    realized = {key: result.total for key, result in compute_realized_pnl(positions, statuses).items()}  # #110, per position
    unrealized = {key: result.total for key, result in compute_unrealized_pnl(positions, statuses, latest_prices).items()}  # #111; raises if an open token has no price
    summaries = build_wallet_summaries(  # per wallet totals, spend, ROI and counts
        trades,  # trades in the window
        realized_pnl=realized,  # realized per position
        unrealized_pnl=unrealized,  # unrealized per position
        positions=positions,  # reuse the positions built above
        as_of=as_of,  # T
    )  # end of the summaries
    return PipelineResult(  # both leaderboards from the same summaries
        as_of=as_of,  # T
        config=config,  # thresholds and N
        pnl_ranking=build_pnl_rankings(summaries, config),  # PNL leaderboard, not filtered (FR-6)
        roi_ranking=build_roi_rankings(summaries, config),  # ROI leaderboard, eligible wallets only
        position_count=len(positions),  # for the summary line
        wallet_summaries=summaries,  # every wallet, kept for --store
        positions=positions,  # kept for --store
        statuses=statuses,  # kept for --store
    )  # end of the result


def store_result(result: PipelineResult, trades: list[Trade], connection, snapshot_id: str | None = None) -> str:
    """Publish one run's leaderboards and wallet summaries as one SQLite snapshot (#177); return its id.

    Uses the schema and writer the results API already reads
    (database.rankings_repository), so stored figures are the ones this run
    printed. Figures are stored as text and read back as Decimal.
    """
    from uuid import uuid4  # a fresh snapshot id per run, as pnl_precompute does

    from database.rankings_repository import create_tables, publish_snapshot  # the results file's schema and writer
    from services.pnl_precompute import build_wallet_summaries as build_stored_summaries  # one summary row per wallet

    snapshot_id = snapshot_id or str(uuid4())  # the caller may fix it, for tests
    create_tables(connection)  # a new file gets its tables
    publish_snapshot(  # one atomic write: rolled back if any row fails
        connection=connection,  # the results file
        snapshot_id=snapshot_id,  # this run
        as_of=result.as_of,  # T
        rankings=result.pnl_ranking,  # PNL leaderboard, top N
        roi_rankings=result.roi_ranking,  # ROI leaderboard, top N eligible
        summaries=build_stored_summaries(trades, result.positions, result.statuses, result.wallet_summaries),  # every wallet
    )  # end of the write
    return snapshot_id  # so the caller can say which snapshot it wrote


def money(value: Decimal) -> str:
    """Round a figure to cents for display only (NFR-2)."""
    return str(value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))  # e.g. -19.50


def percent(value: Decimal | None) -> str:
    """Show ROI as a percentage with two decimals, or a dash when there is no spend."""
    if value is None:  # ROI is undefined when nothing was spent
        return "n/a"  # shown instead of a number
    return str((value * 100).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)) + "%"  # e.g. 12.34%


def format_leaderboard(title: str, rows: list[WalletRanking]) -> str:
    """Return one leaderboard as a plain text table."""
    lines = [title]  # heading
    if not rows:  # nothing passed the filters
        lines.append("  (no wallets met the thresholds)")  # say so rather than print an empty table
        return "\n".join(lines)  # done
    lines.append(f"  {'rank':>4}  {'wallet':<44} {'total':>12} {'realized':>12} {'unrealized':>12} {'spent':>12} {'ROI':>9}  flag")  # header row
    for row in rows:  # one line per wallet
        flag = "incomplete" if row.incomplete else ""  # FR-10 flag carried onto the row
        lines.append(  # the wallet's line
            f"  {row.rank:>4}  {row.wallet:<44} {money(row.total_pnl):>12} {money(row.realized_pnl):>12} "
            f"{money(row.unrealized_pnl):>12} {money(row.total_spent):>12} {percent(row.roi):>9}  {flag}"
        )  # end of the line
    return "\n".join(lines)  # the table


def format_result(result: PipelineResult) -> str:
    """Return the full printout: what the run used, then both leaderboards (trader-ranking NFR-4)."""
    config = result.config  # shorthand
    header = (  # the settings any reader needs to rerun or compare
        f"As of {result.as_of.isoformat()} | 12 month window | {result.position_count} positions\n"
        f"Thresholds: {config.min_distinct_markets} markets, {config.min_trades} trades, "
        f"{config.min_total_spent} spent | N = {config.top_n}"
    )  # end of the header
    return "\n\n".join(  # blank line between sections
        [header, format_leaderboard("PNL leaderboard", result.pnl_ranking), format_leaderboard("ROI leaderboard", result.roi_ranking)]
    )  # the printout


def build_parser() -> argparse.ArgumentParser:
    """Return the command line options."""
    parser = argparse.ArgumentParser(description="Run the PNL pipeline and print both leaderboards.")  # the parser
    parser.add_argument("--case", default="m1_unresolved", help="worked example case: m1_unresolved or m1_resolved")  # which T
    source = parser.add_mutually_exclusive_group()  # one data source per run
    source.add_argument("--live", action="store_true", help="read from SonarX's Snowflake instead of the worked example")  # data source
    source.add_argument("--demo", action="store_true", help="use the synthetic demo dataset (#196) instead of the worked example")  # data source
    parser.add_argument(  # where results go, if anywhere
        "--store", nargs="?", const="default", metavar="PATH",
        help="publish the results to SQLite: prototype/results.db, or PATH if given",
    )  # end of --store
    parser.add_argument("--as-of", help="as of time T with a time zone, required with --live")  # T for live runs
    parser.add_argument("--latest-price", action="append", default=[], help="TOKEN=PRICE for an open position, repeatable")  # marks
    parser.add_argument("--min-markets", type=int, default=spec_config.min_distinct_markets, help="ROI threshold: distinct markets")  # FR-6
    parser.add_argument("--min-trades", type=int, default=spec_config.min_trades, help="ROI threshold: trades")  # FR-6
    parser.add_argument("--min-spent", type=Decimal, default=spec_config.min_total_spent, help="ROI threshold: total spent")  # FR-6
    parser.add_argument("--top-n", type=int, default=spec_config.top_n, help="wallets shown per leaderboard")  # FR-9
    return parser  # ready to parse


def main(argv: list[str] | None = None) -> int:
    """Run the pipeline from command line options and print the result; return an exit code."""
    args = build_parser().parse_args(argv)  # read the options
    config = RankingConfig(  # thresholds and N from the options
        min_distinct_markets=args.min_markets,  # distinct markets
        min_trades=args.min_trades,  # trades
        min_total_spent=args.min_spent,  # total spent
        top_n=args.top_n,  # N
    )  # end of the config
    try:  # turn input problems into a clear message and exit code
        latest_prices = parse_latest_prices(args.latest_price)  # marks from the options
        if args.live:  # SonarX data
            if not args.as_of:  # a live run must say which T it is
                raise ValueError("--live needs --as-of, for example 2026-11-28T00:00:00+00:00")  # stop loudly
            as_of = datetime.fromisoformat(args.as_of)  # parse T
            trades, resolutions = load_live(as_of)  # read and convert
        elif args.demo:  # the synthetic demo dataset
            trades, resolutions, as_of, demo_prices = load_demo_dataset()  # fixture inputs
            latest_prices = {**demo_prices, **latest_prices}  # options override the dataset's prices
        else:  # the worked example
            trades, resolutions, as_of, example_prices = load_worked_example(args.case)  # fixture inputs
            latest_prices = {**example_prices, **latest_prices}  # options override the spec's price
        result = run_pipeline(trades, resolutions, as_of, latest_prices, config)  # every step
    except ValueError as error:  # bad option, missing price or unusable row
        print(f"error: {error}", file=sys.stderr)  # say what went wrong
        return 2  # usage error
    print(format_result(result))  # the leaderboards
    if args.store is not None:  # publish the run to SQLite
        import sqlite3  # standard library (#177)

        from database.sqlite_client import DATABASE_PATH  # prototype/results.db

        path = DATABASE_PATH if args.store == "default" else Path(args.store)  # where to write
        connection = sqlite3.connect(path, timeout=30)  # same settings as database.sqlite_client
        try:  # always close the file
            snapshot_id = store_result(result, trades, connection)  # one snapshot
        finally:
            connection.close()
        print(f"\nStored snapshot {snapshot_id} in {path}")  # say where the results went
    return 0  # success


if __name__ == "__main__":  # run as a script
    sys.exit(main())  # exit with main's code
