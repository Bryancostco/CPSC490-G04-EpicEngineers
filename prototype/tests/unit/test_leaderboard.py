"""Tests for the leaderboard page, P1 (#126): docs/specs/dashboard.md FR-2 to FR-5, FR-16, NFR-2, NFR-4.

The wallets are the ranking spec's worked example (docs/specs/trader-ranking.md):
PNL ranking Y, X, Z, W, V; ROI ranking Y, X, V (Z and W fail the thresholds).
"""
import re  # pull wallet names out of the page in the order they are shown
from dataclasses import replace  # change one field of a wallet
from datetime import datetime, timezone  # a fixed as of time for the pages
from decimal import Decimal  # exact numbers

import pytest  # fixtures and expected errors
from fastapi import FastAPI  # a stand-in for the results API app of #130
from fastapi.testclient import TestClient  # requests the pages without a server

from app.demo_data import demo_as_of, spec_config, spec_example_wallets  # the spec's wallets and thresholds
from app.leaderboard import create_app, create_router, format_money, format_percent  # the page under test
from services import leaderboard_results  # to prove pages do not rank again
from services.leaderboard_results import build_leaderboard_results  # the ahead of time step


def make_client(wallets=None, source_note=None):
    """Build the page around precomputed results and return a test client."""
    results = build_leaderboard_results(wallets or spec_example_wallets(), spec_config, demo_as_of)
    return TestClient(create_app(results, source_note))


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
    assert "12 months ending at the as of time" in html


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
    results = build_leaderboard_results(spec_example_wallets(), spec_config, demo_as_of)
    with pytest.raises(Exception):
        results.as_of = datetime(2000, 1, 1, tzinfo=timezone.utc)


def test_landing_page_opens_the_leaderboard():
    """Page flow (docs/design/dashboard-flow.md): opening the dashboard lands on the leaderboard."""
    response = make_client().get("/", follow_redirects=False)
    assert response.status_code == 307
    assert response.headers["location"] == "/leaderboard"


def test_page_router_can_be_included_in_another_fastapi_app():
    """The page is a router, so the results API app (#130) can serve it beside its JSON endpoints."""
    results = build_leaderboard_results(spec_example_wallets(), spec_config, demo_as_of)
    api = FastAPI()

    @api.get("/")
    def root():
        return {"message": "API is running"}  # the results API keeps its own /

    api.include_router(create_router(results))
    client = TestClient(api)
    assert client.get("/").json() == {"message": "API is running"}
    assert wallets_shown(client.get("/leaderboard").text) == ["Y", "X", "Z", "W", "V"]
