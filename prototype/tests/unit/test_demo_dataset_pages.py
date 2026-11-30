"""Tests for the dashboard running on the synthetic demo dataset (#196).

app.demo_data.demo_dataset_results() runs the pipeline once per window
(7d, 30d, 90d, all) on tests/fixtures/demo_dataset.json, ahead of any page
request, and the pages read the stored results (dashboard spec NFR-2).
"""
from datetime import timedelta  # window starts

import pytest  # fixtures
from fastapi.testclient import TestClient  # requests the pages without a server

from app.demo_data import dataset_note, demo_dataset_results, window_days
from app.leaderboard import create_app
from app.run_pipeline import load_demo_dataset, run_pipeline, spec_config
from services import leaderboard_results  # to prove pages do not rank again

W = "0x" + "2" * 40  # the worked example wallet, re-addressed in the dataset


@pytest.fixture(scope="module")
def results():
    """All four windows, built once for the module."""
    return demo_dataset_results()


@pytest.fixture(scope="module")
def client(results):
    return TestClient(create_app(results, dataset_note))


def test_every_approved_window_is_computed(results):
    assert set(results) == {"7d", "30d", "90d", "all"}
    assert all(r.window == key for key, r in results.items())


def test_all_time_matches_the_run_command_on_the_same_dataset(results):
    """Dashboard NFR-3: the page's figures equal what the pipeline command produces for the same data and T."""
    trades, resolutions, as_of, prices = load_demo_dataset()
    expected = run_pipeline(trades, resolutions, as_of, prices, spec_config)
    stored = results["all"]
    assert [(w.wallet, w.rank, w.total_pnl) for w in stored.pnl_ranking] == [
        (w.wallet, w.rank, w.total_pnl) for w in expected.pnl_ranking
    ]
    assert [(w.wallet, w.rank, w.roi) for w in stored.roi_ranking] == [
        (w.wallet, w.rank, w.roi) for w in expected.roi_ranking
    ]


def test_every_window_matches_the_run_command_on_that_windows_trades(results):
    """Dashboard NFR-3 for every window: the stored rankings equal run_pipeline on the same window's trades and T."""
    trades, resolutions, as_of, prices = load_demo_dataset()
    for window, days in window_days.items():
        start = as_of - timedelta(days=days) if days is not None else None
        in_window = [t for t in trades if start is None or t.block_time >= start]
        expected = run_pipeline(in_window, resolutions, as_of, prices, spec_config)
        stored = results[window]
        assert [(w.wallet, w.rank, w.total_pnl, w.roi) for w in stored.pnl_ranking] == [
            (w.wallet, w.rank, w.total_pnl, w.roi) for w in expected.pnl_ranking
        ], window
        assert [(w.wallet, w.rank) for w in stored.roi_ranking] == [(w.wallet, w.rank) for w in expected.roi_ranking], window


def test_all_time_fills_a_top_100_in_both_rankings(results):
    assert len(results["all"].pnl_ranking) == 100
    assert len(results["all"].roi_ranking) == 100


def test_each_window_counts_only_its_own_trades(results):
    """A wallet's trade count in a window equals its trades at or after T minus the window's days."""
    trades, _, as_of, _ = load_demo_dataset()
    for window, days in window_days.items():
        start = as_of - timedelta(days=days) if days is not None else None
        row = results[window].pnl_ranking[0]
        expected = sum(1 for t in trades if t.wallet == row.wallet and (start is None or t.block_time >= start))
        assert row.trade_count == expected, window


def test_windows_hold_different_results(results):
    leaders = {window: r.pnl_ranking[0].wallet for window, r in results.items()}
    assert len(set(leaders.values())) > 1
    assert results["7d"].pnl_ranking[0].total_pnl != results["all"].pnl_ranking[0].total_pnl


def test_wallet_w_keeps_the_spec_figures(results):
    """W's trades are the position spec's worked example: total PNL -6.00 and win rate 50% (trader-ranking 'Metrics for wallet W')."""
    stored = results["all"]
    assert stored.pnl_row(W).total_pnl.quantize(0) == -6  # -6.00
    assert str(stored.behavior_for(W).win_rate) == "0.5"
    assert [p.realized_pnl for p in stored.positions_for(W)] == [pytest.approx(44), pytest.approx(-50)]


def test_every_ranked_wallet_has_positions_and_behavior_stored(results):
    for window, stored in results.items():
        for row in stored.pnl_ranking:
            assert stored.positions_for(row.wallet), (window, row.wallet)
            assert stored.behavior_for(row.wallet) is not None, (window, row.wallet)


def test_leaderboard_page_shows_100_wallets_and_the_dataset_note(client):
    html = client.get("/leaderboard").text
    assert html.count('<a href="/wallet/0x') == 100
    assert "synthetic dataset" in html


def test_switching_window_on_the_page(client, results):
    html = client.get("/leaderboard?window=7d").text
    assert results["7d"].pnl_ranking[0].wallet in html
    assert "Window: the 7 days ending at the as of time." in html


def test_short_window_roi_ranking_can_be_empty_and_says_so(client, results):
    """The spec's ROI thresholds (10 markets, 30 trades, 1,000 USD) are set for 12 months; no demo wallet meets them in 7 days."""
    if results["7d"].roi_ranking:
        pytest.skip("some wallet meets the thresholds in 7 days")
    assert "No wallets in this ranking." in client.get("/leaderboard?window=7d&sort=roi").text


def test_wallet_page_for_the_top_wallet_shows_positions_and_behavior(client, results):
    top = results["all"].pnl_ranking[0].wallet
    html = client.get(f"/wallet/{top}?window=all").text
    assert f"<h1>Wallet {top}</h1>" in html
    assert "Closed positions (" in html and "Open positions (" in html
    assert "Trading behavior" in html and "No trading behavior is stored" not in html


def test_pages_do_not_recompute(client, monkeypatch):
    def must_not_run(*args, **kwargs):
        raise AssertionError("a page request must not recompute")

    monkeypatch.setattr(leaderboard_results, "build_pnl_rankings", must_not_run)
    monkeypatch.setattr(leaderboard_results, "build_roi_rankings", must_not_run)
    for window in ("7d", "30d", "90d", "all"):
        assert client.get(f"/leaderboard?window={window}").status_code == 200
    assert client.get(f"/wallet/{W}?window=all").status_code == 200
