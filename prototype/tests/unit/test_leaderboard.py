"""Tests for the leaderboard page, P1 (#126, #127): docs/specs/dashboard.md FR-2 to FR-7, FR-16, NFR-2, NFR-4.

The wallets are the ranking spec's worked example (docs/specs/trader-ranking.md):
PNL ranking Y, X, Z, W, V; ROI ranking Y, X, V (Z and W fail the thresholds).
The demo files them under the all-time window (see app/demo_data.py).
"""
import re  # pull wallet names out of the page in the order they are shown
from dataclasses import replace  # change one field of a wallet
from datetime import datetime, timezone  # a fixed as of time for the pages
from decimal import Decimal  # exact numbers

import pytest  # fixtures and expected errors
from fastapi import FastAPI  # a stand-in for the results API app of #130
from fastapi.testclient import TestClient  # requests the pages without a server

from app.demo_data import demo_as_of, demo_window, spec_config, spec_example_wallets  # the spec's wallets
from app.leaderboard import create_app, create_router, format_money, format_percent  # the page under test
from services import leaderboard_results  # to prove pages do not rank again
from services.leaderboard_results import build_leaderboard_results  # the ahead of time step


def make_results(wallets=None, window=demo_window):
    """Rank the wallets once for one window, as the pipeline would ahead of time."""
    return build_leaderboard_results(wallets or spec_example_wallets(), spec_config, demo_as_of, window)


def make_client(wallets=None, source_note=None, results_by_window=None):
    """Build the page around precomputed results and return a test client."""
    if results_by_window is None:  # by default only the demo window has results
        results_by_window = {demo_window: make_results(wallets)}
    return TestClient(create_app(results_by_window, source_note))


def wallets_shown(html: str) -> list[str]:
    """Return the wallet names in the order the table lists them."""
    return re.findall(r"<td>\d+</td>\s*<td>([^<\s]+)", html)  # rank cell, then wallet cell


def test_default_sort_is_total_pnl():
    """FR-2: the page opens on a ranking with no sort chosen, and it is the PNL ranking."""
    html = make_client().get("/leaderboard").text
    assert wallets_shown(html) == ["Y", "X", "Z", "W", "V"]


def test_each_row_shows_rank_wallet_and_figures():
    """FR-2: each row has rank, address, realized PNL, unrealized PNL, total PNL and ROI."""
    html = make_client().get("/leaderboard?sort=total_pnl").text
    first_row = re.search(r"<tr>\s*<td>1</td>(.*?)</tr>", html, re.S).group(1)
    cells = re.findall(r"<td[^>]*>(.*?)</td>", first_row, re.S)
    # wallet Y: PNL 1,000.00 all realized, ROI 50.00%, win rate not built yet
    assert [c.strip() for c in cells[:5]] == ["Y", "1,000.00", "0.00", "1,000.00", "50.00%"]


def test_win_rate_column_is_present_but_empty_until_metrics_exist():
    """FR-2 names win rate; it is empty (not zero) until the behavior metrics (#119) exist."""
    html = make_client().get("/leaderboard").text
    assert "<th>Win rate</th>" in html
    assert "(#119)" in html


def test_sort_by_total_pnl_shows_the_pnl_ranking_with_tie_break():
    """FR-4: all wallets, highest total PNL first; X and Y tie at 1,000.00 and Y wins on ROI."""
    html = make_client().get("/leaderboard?sort=total_pnl").text
    order = wallets_shown(html)
    assert order == ["Y", "X", "Z", "W", "V"]  # W at -6.00 ranks above V at -200.00


def test_sort_by_roi_shows_only_eligible_wallets_highest_roi_first():
    """FR-5: Z has the highest ROI but fails the thresholds, so the ROI ranking leaves it out."""
    html = make_client().get("/leaderboard?sort=roi").text
    order = wallets_shown(html)
    assert order == ["Y", "X", "V"]
    assert "Z" not in order and "W" not in order


def test_a_wallet_below_the_thresholds_is_in_the_pnl_sort_but_not_the_roi_sort():
    """Acceptance criterion: wallet Z is present for total PNL and missing for ROI."""
    client = make_client()
    assert "Z" in wallets_shown(client.get("/leaderboard?sort=total_pnl").text)
    assert "Z" not in wallets_shown(client.get("/leaderboard?sort=roi").text)


def test_unknown_sort_is_rejected_not_guessed():
    """An unknown sort value gets an error instead of a silent default."""
    response = make_client().get("/leaderboard?sort=winrate")
    assert response.status_code == 400
    assert "sort must be total_pnl or roi" in response.text


def test_page_shows_as_of_time_and_window():
    """FR-3: the as of time and the window the ranking was run with are on the page."""
    html = make_client().get("/leaderboard").text
    assert "2026-04-01 00:00 UTC" in html
    assert "Window: all trades up to the as of time." in html


def test_roi_ranking_shows_thresholds_and_n():
    """FR-3: for the ROI ranking the page shows the minimum activity thresholds and N."""
    html = make_client().get("/leaderboard?sort=roi").text
    assert "at least 10 markets" in html
    assert "at least 30 trades" in html
    assert "at least 1,000.00 USD spent" in html
    assert "Top 100 wallets" in html


def test_incomplete_wallet_is_flagged_on_its_row():
    """FR-16: a wallet flagged incomplete shows the flag on its row on P1."""
    wallets = [replace(w, incomplete=(w.wallet == "X")) for w in spec_example_wallets()]
    html = make_client(wallets).get("/leaderboard").text
    x_row = re.search(r"<tr>\s*<td>2</td>(.*?)</tr>", html, re.S).group(1)
    assert "incomplete" in x_row
    y_row = re.search(r"<tr>\s*<td>1</td>(.*?)</tr>", html, re.S).group(1)
    assert "incomplete" not in y_row


def test_pages_read_stored_results_and_do_not_rank_again(monkeypatch):
    """NFR-2: after the results are built, a page request never runs the ranking code."""
    client = make_client()  # rankings are computed here, once

    def must_not_run(*args, **kwargs):
        raise AssertionError("a page request must not recompute rankings")

    monkeypatch.setattr(leaderboard_results, "build_pnl_rankings", must_not_run)
    monkeypatch.setattr(leaderboard_results, "build_roi_rankings", must_not_run)
    assert client.get("/leaderboard?sort=total_pnl").status_code == 200
    assert client.get("/leaderboard?sort=roi").status_code == 200


def test_wallet_names_are_escaped():
    """A wallet value with markup is shown as text, never run as HTML."""
    wallets = [replace(w, wallet="<script>alert(1)</script>" if w.wallet == "Y" else w.wallet) for w in spec_example_wallets()]
    html = make_client(wallets).get("/leaderboard").text
    assert "<script>alert(1)</script>" not in html
    assert "&lt;script&gt;" in html


def test_source_note_is_shown_only_when_given():
    """The demo data warning appears when it is passed in and not otherwise."""
    assert "Demo data" in make_client(source_note="Demo data: example").get("/leaderboard").text
    assert "Demo data" not in make_client().get("/leaderboard").text


@pytest.mark.parametrize(
    "value, expected",
    [
        (Decimal("1000"), "1,000.00"),
        (Decimal("-6"), "-6.00"),
        (Decimal("12.345"), "12.35"),  # half up, rounded only for display (NFR-4)
        (Decimal("0.005"), "0.01"),
        (None, "—"),  # nothing to show is empty, never zero
    ],
)
def test_money_is_rounded_only_when_displayed(value, expected):
    """NFR-4: figures are exact decimals and rounded to the cent only when shown."""
    assert format_money(value) == expected


@pytest.mark.parametrize(
    "value, expected",
    [
        (Decimal("0.2"), "20.00%"),
        (Decimal("-0.025"), "-2.50%"),
        (Decimal("2.25"), "225.00%"),
        (None, "—"),  # trader-ranking.md FR-18: empty ROI is not zero
    ],
)
def test_roi_is_shown_as_a_percentage_and_empty_stays_empty(value, expected):
    """ROI is a ratio shown as a percentage; an empty ROI is never shown as 0%."""
    assert format_percent(value) == expected


def test_results_are_frozen_so_requests_cannot_change_them():
    """The stored results cannot be edited by a page request."""
    results = make_results()
    with pytest.raises(Exception):
        results.as_of = datetime(2000, 1, 1, tzinfo=timezone.utc)


def test_landing_page_opens_the_leaderboard():
    """Page flow (docs/design/dashboard-flow.md): opening the dashboard lands on the leaderboard."""
    response = make_client().get("/", follow_redirects=False)
    assert response.status_code == 307
    assert response.headers["location"] == "/leaderboard"


def test_page_router_can_be_included_in_another_fastapi_app():
    """The page is a router, so the results API app (#130) can serve it beside its JSON endpoints."""
    api = FastAPI()

    @api.get("/")
    def root():
        return {"message": "API is running"}  # the results API keeps its own /

    api.include_router(create_router({demo_window: make_results()}))
    client = TestClient(api)
    assert client.get("/").json() == {"message": "API is running"}
    assert wallets_shown(client.get("/leaderboard").text) == ["Y", "X", "Z", "W", "V"]


# --- Time window filter (#127, dashboard spec FR-6, dashboard-questions.md §4 item 4) ---


def by_wallet(name, pnl, roi):
    """A spec wallet with different figures, standing in for the same wallet in another window."""
    wallet = next(w for w in spec_example_wallets() if w.wallet == name)
    return replace(wallet, total_pnl=Decimal(pnl), realized_pnl=Decimal(pnl), roi=Decimal(roi))


def two_window_client():
    """All-time holds the spec's wallets; 30d holds the same wallets with other figures."""
    thirty_days = [
        by_wallet("X", "50.00", "0.01"),
        by_wallet("Y", "-10.00", "-0.005"),
        by_wallet("V", "400.00", "0.05"),
        by_wallet("Z", "5.00", "0.0125"),
        by_wallet("W", "1.00", "0.0083"),
    ]
    return make_client(results_by_window={"all": make_results(), "30d": make_results(thirty_days, "30d")})


def test_the_window_control_offers_exactly_the_approved_windows():
    """dashboard-questions.md §4 item 4: 7d, 30d, 90d and all-time, and no custom range."""
    html = make_client().get("/leaderboard").text
    nav = re.search(r'<nav aria-label="Time window">(.*?)</nav>', html, re.S).group(1)
    assert re.findall(r"window=(\w+)", nav) == ["7d", "30d", "90d", "all"]
    assert re.findall(r">([^<]+)</a>", nav) == ["7 days", "30 days", "90 days", "All time"]


def test_changing_the_window_shows_that_windows_ranking_on_the_same_page():
    """FR-6: picking another window updates P1 for that window, at the same page address."""
    client = two_window_client()
    assert wallets_shown(client.get("/leaderboard?window=all").text) == ["Y", "X", "Z", "W", "V"]
    response = client.get("/leaderboard?window=30d")
    assert response.status_code == 200
    assert response.url.path == "/leaderboard"
    assert wallets_shown(response.text) == ["V", "X", "Z", "W", "Y"]
    assert "Window: the 30 days ending at the as of time." in response.text


def test_window_and_sort_combine():
    """The ROI sort in the 30 day window ranks only that window's eligible wallets."""
    html = two_window_client().get("/leaderboard?window=30d&sort=roi").text
    assert wallets_shown(html) == ["V", "X", "Y"]  # Z and W still fail the thresholds


def test_window_and_sort_links_keep_the_other_choice():
    """Changing the window keeps the sort, and changing the sort keeps the window."""
    html = make_client().get("/leaderboard?window=all&sort=roi").text
    assert 'href="?sort=roi&amp;window=30d"' in html  # window links keep sort=roi
    assert 'href="?sort=total_pnl&amp;window=all"' in html  # sort links keep window=all
    assert re.search(r'window=all"\s+aria-current="true"', html)  # the chosen window is marked


def test_a_window_without_results_says_so_and_lists_no_wallets():
    """NFR-2: a window with no precomputed results is not computed on request; the page says so."""
    response = make_client().get("/leaderboard?window=7d")
    assert response.status_code == 200
    assert wallets_shown(response.text) == []
    assert "Rankings for the 7 days ending at the as of time have not been computed yet." in response.text


def test_unknown_window_is_rejected_not_guessed():
    """Only the approved windows: a custom range or a typo gets an error, not a default."""
    for bad in ("1y", "12m", "custom", ""):
        response = make_client().get(f"/leaderboard?window={bad}")
        assert response.status_code == 400
        assert "window must be one of 7d, 30d, 90d, all" in response.text


def test_default_window_is_all_time():
    """With no window picked the page shows all-time (placeholder until dashboard spec OQ-2)."""
    html = make_client().get("/leaderboard").text
    assert re.search(r'window=all"\s+aria-current="true"', html)


def test_result_sets_must_be_filed_under_their_own_window():
    """A 30d result set filed as 7d would mislabel every figure, so the page refuses to start."""
    with pytest.raises(ValueError, match="filed under"):
        create_app({"7d": make_results(window="30d")})


def test_result_sets_must_use_an_approved_window():
    """Neither the page nor the results accept a window outside the approved list."""
    with pytest.raises(ValueError, match="unknown window"):
        create_app({"1y": make_results()})
    with pytest.raises(ValueError, match="window must be one of"):
        make_results(window="12m")


def test_pages_do_not_rank_again_when_the_window_changes(monkeypatch):
    """NFR-2: switching windows reads stored results; the ranking code never runs."""
    client = two_window_client()

    def must_not_run(*args, **kwargs):
        raise AssertionError("a page request must not recompute rankings")

    monkeypatch.setattr(leaderboard_results, "build_pnl_rankings", must_not_run)
    monkeypatch.setattr(leaderboard_results, "build_roi_rankings", must_not_run)
    for window in ("all", "30d", "7d"):
        assert client.get(f"/leaderboard?window={window}").status_code == 200
