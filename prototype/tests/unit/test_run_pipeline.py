"""Tests for app.run_pipeline: the end to end run reproduces the spec's worked example (#181)."""
from decimal import Decimal  # exact numbers

import pytest  # test helpers

from app.run_pipeline import (  # the module under test
    load_worked_example,  # fixture inputs for one case
    main,  # the command line entry point
    parse_latest_prices,  # TOKEN=PRICE parser
    run_pipeline,  # every pipeline step in order
    spec_config,  # the spec's starting thresholds
)
from services.pnl_ranking import RankingConfig  # thresholds and N

wallet_w = "0xwallet_w"  # the worked example's wallet
open_thresholds = RankingConfig(min_distinct_markets=1, min_trades=1, min_total_spent=Decimal("1"), top_n=100)  # lets W into ROI


def wallet_row(case: str, config: RankingConfig = spec_config):
    """Return wallet W's PNL leaderboard row for one worked example case."""
    trades, resolutions, as_of, prices = load_worked_example(case)  # fixture inputs
    result = run_pipeline(trades, resolutions, as_of, prices, config)  # run every step
    return next(row for row in result.pnl_ranking if row.wallet == wallet_w)  # W's row


def test_m1_unresolved_matches_the_spec_wallet_totals():
    row = wallet_row("m1_unresolved")  # M1 still open at T
    assert row.realized_pnl == Decimal("-18.00")  # 32.00 - 50.00
    assert row.unrealized_pnl == Decimal("-1.50")  # (0.55 - 0.60) x 30
    assert row.total_pnl == Decimal("-19.50")  # realized + unrealized


def test_m1_resolved_matches_the_spec_wallet_totals():
    row = wallet_row("m1_resolved")  # M1 resolved YES by T
    assert row.realized_pnl == Decimal("-6.00")  # 44.00 - 50.00
    assert row.unrealized_pnl == Decimal("0")  # nothing left open
    assert row.total_pnl == Decimal("-6.00")  # realized only


def test_figures_stay_exact_decimals():
    row = wallet_row("m1_unresolved")  # any case
    assert all(isinstance(value, Decimal) for value in (row.realized_pnl, row.unrealized_pnl, row.total_pnl))  # NFR-2


def test_spec_thresholds_keep_w_out_of_roi_but_in_pnl():
    trades, resolutions, as_of, prices = load_worked_example("m1_unresolved")  # fixture inputs
    result = run_pipeline(trades, resolutions, as_of, prices, spec_config)  # spec thresholds
    assert [row.wallet for row in result.pnl_ranking] == [wallet_w]  # PNL ranking is not filtered
    assert result.roi_ranking == []  # 2 markets and 4 trades are below 10 and 30


def test_open_position_without_a_latest_price_stops_the_run():
    trades, resolutions, as_of, _ = load_worked_example("m1_unresolved")  # fixture inputs
    with pytest.raises(ValueError):  # never mark an open position at a guessed price
        run_pipeline(trades, resolutions, as_of, {}, spec_config)  # no prices given


def test_parse_latest_prices_reads_token_price_pairs():
    assert parse_latest_prices(["M1_YES=0.55", " M2_NO = 0.10 "]) == {"M1_YES": Decimal("0.55"), "M2_NO": Decimal("0.10")}  # exact


def test_parse_latest_prices_refuses_a_malformed_pair():
    with pytest.raises(ValueError):  # no equals sign
        parse_latest_prices(["M1_YES"])  # malformed


def test_main_prints_both_leaderboards_with_t_thresholds_and_n(capsys):
    assert main([]) == 0  # default run succeeds
    out = capsys.readouterr().out  # what was printed
    assert "As of 2026-02-25T00:00:00+00:00" in out  # T stated (trader-ranking NFR-4)
    assert "Thresholds: 10 markets, 30 trades, 1000 spent | N = 100" in out  # thresholds and N stated
    assert "PNL leaderboard" in out and "ROI leaderboard" in out  # both leaderboards
    assert "-19.50" in out  # W's total, rounded only for display


def test_main_with_open_thresholds_shows_w_in_roi(capsys):
    assert main(["--case", "m1_resolved", "--min-markets", "1", "--min-trades", "1", "--min-spent", "1"]) == 0  # run
    roi_section = capsys.readouterr().out.split("ROI leaderboard")[1]  # the ROI table
    assert wallet_w in roi_section and "-5.00%" in roi_section  # -6.00 / 120.00


def test_main_reports_a_bad_case_with_exit_code_2(capsys):
    assert main(["--case", "nope"]) == 2  # usage error
    assert "--case must be one of" in capsys.readouterr().err  # says why


def test_live_run_requires_as_of(capsys):
    assert main(["--live"]) == 2  # refused before touching Snowflake
    assert "--live needs --as-of" in capsys.readouterr().err  # says why
