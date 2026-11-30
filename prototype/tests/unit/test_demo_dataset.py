"""Tests for #196: the synthetic demo dataset and storing a run in SQLite.

One test per Definition of done item on #196, plus the sizes it suggests. The
dataset is made up (tests/fixtures/make_demo_dataset.py); these tests check
its shape and that the pipeline runs on it, not that its figures are real.
"""
import importlib.util  # load the generator script from tests/fixtures
import json  # read the fixture
import re  # the dashboard's address pattern
import sqlite3  # read back the stored snapshot
import sys  # register the generator module while it loads
from datetime import datetime, timedelta  # window checks
from decimal import Decimal  # exact numbers (NFR-2)
from pathlib import Path  # fixture paths

import pytest  # fixtures and error checks

from app.run_pipeline import (  # the module under test
    demo_dataset_path,  # where the dataset lives
    load_demo_dataset,  # dataset to pipeline inputs
    load_worked_example,  # the spec's example, for the small store test
    main,  # the command line entry point
    run_pipeline,  # every step in order
    spec_config,  # the spec's starting thresholds
    store_result,  # publish to SQLite
)
from database.rankings_repository import get_all_rankings, get_current_snapshot_id  # what the results API reads
from database.summaries_repository import get_all_wallet_summaries  # stored wallet summaries
from services.resolutions import open_status  # open or closed

fixtures_dir = Path(__file__).resolve().parents[1] / "fixtures"  # prototype/tests/fixtures
w_address = "0x" + "2" * 40  # wallet W's dashboard demo address


def load_generator():
    """Import tests/fixtures/make_demo_dataset.py, which is a script rather than a package module."""
    spec = importlib.util.spec_from_file_location("make_demo_dataset", fixtures_dir / "make_demo_dataset.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module  # dataclasses look their module up while it loads
    try:
        spec.loader.exec_module(module)
    finally:
        sys.modules.pop(spec.name, None)  # leave no trace for other tests
    return module


@pytest.fixture(scope="module")
def dataset() -> dict:
    """The fixture as stored."""
    return json.loads(demo_dataset_path.read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def demo_inputs():
    """Trades, resolutions, T and latest prices, read the way run_pipeline.py reads them."""
    return load_demo_dataset()


@pytest.fixture(scope="module")
def demo_run(demo_inputs):
    """One pipeline run on the dataset with the spec's thresholds."""
    trades, resolutions, as_of, prices = demo_inputs
    return run_pipeline(trades, resolutions, as_of, prices, spec_config)


def passes(summary, config=spec_config) -> dict[str, bool]:
    """Which ROI thresholds one wallet summary passes (trader-ranking FR-6)."""
    return {
        "markets": summary.distinct_markets >= config.min_distinct_markets,
        "trades": summary.trade_count >= config.min_trades,
        "spent": summary.total_spent >= config.min_total_spent,
    }


# --- DoD 1: the dataset is in tests/fixtures and is the same on every run ---------


def test_the_generator_makes_the_same_dataset_on_every_run():
    """A fixed seed: two builds in one process are identical."""
    generator = load_generator()
    assert generator.render(generator.build()) == generator.render(generator.build())


def test_the_stored_fixture_is_what_the_generator_makes():
    """The committed file is current, so rerunning the script changes nothing."""
    generator = load_generator()
    assert demo_dataset_path.read_text(encoding="utf-8") == generator.render(generator.build())


# --- Sizes suggested on #196 ------------------------------------------------------


def test_sizes_match_the_issue(dataset):
    """About 150 wallets, 40 markets (about 10 open), about 6,000 trades, 30 to 60 trades for wallets that pass."""
    demo_markets = [m for m in dataset["market_categories"] if m.startswith("D")]  # W's M1 and M2 are extra
    open_markets = {token.split("_")[0] for token in dataset["latest_prices"]}
    assert 140 <= len(dataset["wallet_profiles"]) <= 160
    assert len(demo_markets) == 40
    assert len(open_markets) == 10
    assert len({r["market"] for r in dataset["resolutions"]} & set(demo_markets)) == 30
    assert 5_000 <= len(dataset["trades"]) <= 7_500
    assert len(set(dataset["market_categories"].values())) >= 4  # several categories


def test_every_trade_is_inside_the_12_month_window(dataset):
    """Trades fall between T minus 365 days and T, so a 12 month run sees all of them."""
    as_of, start = datetime.fromisoformat(dataset["as_of"]), datetime.fromisoformat(dataset["window_start"])
    times = [datetime.fromisoformat(t["block_time"]) for t in dataset["trades"]]
    assert start <= min(times) and max(times) <= as_of


def test_windows_hold_different_trades(demo_inputs):
    """The 7, 30, 90 day and all time windows each hold more trades than the one before."""
    trades, _, as_of, _ = demo_inputs
    counts = [sum(t.block_time > as_of - timedelta(days=days) for t in trades) for days in (7, 30, 90, 365)]
    assert 0 < counts[0] < counts[1] < counts[2] < counts[3] == len(trades)


def test_wallet_addresses_are_ones_the_dashboard_search_accepts(dataset):
    """Every wallet looks like a proxy wallet address, so the wallet lookup page can find it."""
    assert all(re.fullmatch(r"0x[0-9a-f]{40}", wallet) for wallet in dataset["wallet_profiles"])


def test_trades_are_in_chain_order(dataset):
    """Block number and log index never go backwards in time, so FIFO sees trades in order (FR-2)."""
    keys = [(t["block_number"], t["log_index"]) for t in dataset["trades"]]
    assert keys == sorted(keys) and len(set(keys)) == len(keys)


# --- DoD 3: ROI has 100 eligible wallets, and each threshold is failed -------------


def test_roi_ranking_has_at_least_100_eligible_wallets(demo_run):
    """At least 100 wallets pass all three thresholds, so the ROI leaderboard fills its top 100."""
    eligible = [s for s in demo_run.wallet_summaries if all(passes(s).values())]
    assert len(eligible) >= 100
    assert len(demo_run.roi_ranking) == spec_config.top_n


@pytest.mark.parametrize("threshold", ["markets", "trades", "spent"])
def test_some_wallet_fails_only_this_threshold(demo_run, threshold):
    """At least one wallet fails each threshold on its own, so the dashboard can show each filter working."""
    assert any(
        not passes(s)[threshold] and all(ok for name, ok in passes(s).items() if name != threshold)
        for s in demo_run.wallet_summaries
    )


# --- DoD 4: open positions and the incomplete flag ----------------------------------


def test_some_wallets_have_open_positions_with_unrealized_pnl(demo_run):
    """Open markets leave open positions at T, so unrealized PNL is not zero everywhere."""
    assert any(status.status == open_status for status in demo_run.statuses.values())
    assert any(s.unrealized_pnl != 0 for s in demo_run.wallet_summaries)


def test_some_wallets_are_flagged_incomplete(dataset, demo_run):
    """The wallets that sell shares they never bought are flagged incomplete (pnl-calculation FR-5)."""
    flagged = {s.wallet for s in demo_run.wallet_summaries if s.incomplete}
    planned = {w for w, profile in dataset["wallet_profiles"].items() if profile == "incomplete"}
    assert flagged and flagged == planned


def test_worked_example_wallet_w_keeps_its_spec_figures(demo_run):
    """W is in the dataset unchanged: with both of its markets resolved, realized −6.00, unrealized 0, total −6.00."""
    w = next(s for s in demo_run.wallet_summaries if s.wallet == w_address)
    assert (w.realized_pnl, w.unrealized_pnl, w.total_pnl, w.total_spent) == (
        Decimal("-6.00"), Decimal("0"), Decimal("-6.00"), Decimal("120.00")
    )


def test_large_winners_and_losers_sit_at_the_two_ends(dataset, demo_run):
    """The large winners lead the PNL leaderboard and the large losers are at the bottom of all wallets."""
    profile = dataset["wallet_profiles"]
    ordered = sorted(demo_run.wallet_summaries, key=lambda s: s.total_pnl, reverse=True)
    assert {profile[s.wallet] for s in ordered[:4]} == {"large_winner"}
    assert {profile[s.wallet] for s in ordered[-4:]} == {"large_loser"}


# --- DoD 2: run_pipeline.py runs on it and stores the results in SQLite ------------


def test_main_runs_the_demo_and_stores_a_snapshot(tmp_path, demo_run, capsys):
    """`run_pipeline.py --demo --store PATH` exits 0 and writes both leaderboards and every wallet summary."""
    path = tmp_path / "results.db"
    assert main(["--demo", "--store", str(path)]) == 0
    assert f"in {path}" in capsys.readouterr().out
    connection = sqlite3.connect(path)
    try:
        pnl, roi = get_all_rankings(connection, "PNL"), get_all_rankings(connection, "ROI")
        summaries = get_all_wallet_summaries(connection)
    finally:
        connection.close()
    assert len(pnl) == len(roi) == spec_config.top_n
    assert len(summaries) == len(demo_run.wallet_summaries)
    stored = [(row[1], row[2], row[3]) for row in pnl]  # wallet, rank, total PNL
    assert stored == [(r.wallet, r.rank, r.total_pnl) for r in demo_run.pnl_ranking]  # same as printed, exact Decimals


def test_store_result_also_works_on_the_worked_example():
    """store_result is not tied to the demo: the worked example publishes one wallet's summary."""
    trades, resolutions, as_of, prices = load_worked_example("m1_resolved")
    result = run_pipeline(trades, resolutions, as_of, prices, spec_config)
    connection = sqlite3.connect(":memory:")
    try:
        assert store_result(result, trades, connection, snapshot_id="worked-example") == "worked-example"
        assert get_current_snapshot_id(connection) == "worked-example"
        assert len(get_all_wallet_summaries(connection)) == 1
        assert get_all_rankings(connection, "ROI") == []  # W fails the spec's thresholds
    finally:
        connection.close()


def test_demo_and_live_cannot_be_combined():
    """One data source per run."""
    with pytest.raises(SystemExit) as stopped:
        main(["--demo", "--live"])
    assert stopped.value.code == 2
