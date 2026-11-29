"""Tests for the wallet lookup page's search and positions tables (#128).

docs/specs/dashboard.md FR-1, FR-9, FR-10, FR-12, FR-13 and NFR-2, and #36's
"When the user enters an address that is not in the data or is malformed, the
system shall show a clear message instead of an error."

Positions come from the position spec's worked example
(tests/fixtures/pnl_worked_example.json): wallet W holds A (M1 YES) and B
(M2 NO). With M1 resolved both are closed, realized 44.00 and -50.00. With M1
unresolved, A is open, marked at 0.55 with unrealized -1.50.
"""
from dataclasses import replace  # relabel wallets
from datetime import datetime, timedelta, timezone  # times for hand built trades
from decimal import Decimal  # exact numbers

import pytest  # fixtures and expected errors
from fastapi.testclient import TestClient  # requests the pages without a server

from app.demo_data import demo_address, demo_as_of, demo_positions, spec_config, spec_example_wallets
from app.leaderboard import create_app
from services import leaderboard_results  # to prove pages do not rank again
from services.leaderboard_results import build_leaderboard_results
from services.positions import Trade, build_positions
from services.realized_pnl import compute_realized_pnl
from services.resolutions import set_status
from services.unrealized_pnl import compute_unrealized_pnl
from services.wallet_positions import build_position_rows

A = demo_address  # spec letters to the made up demo addresses
W = A["W"]
NOBODY = "0x" + "9" * 40  # well formed, not in the results


def client_with(positions=None):
    """The dashboard on the spec's five wallets, with the given stored positions."""
    results = build_leaderboard_results(spec_example_wallets(), spec_config, demo_as_of, "all", None, positions)
    return TestClient(create_app({"all": results}))


def rows_from(trades, resolutions, as_of, prices):
    """Run the pipeline steps ahead of time and return the stored position rows."""
    positions = build_positions(trades, as_of=as_of)
    statuses = set_status(positions, resolutions, as_of)
    return build_position_rows(
        positions, statuses, compute_realized_pnl(positions, statuses),
        compute_unrealized_pnl(positions, statuses, prices), prices,
    )


def section(html: str, heading: str) -> str:
    """Return the HTML from a heading to the end of its table."""
    start = html.index(heading)
    return html[start:html.index("</table>", start)]


# --- FR-1, FR-9: entering a wallet address opens its page ---


def test_leaderboard_has_a_wallet_search_box():
    """FR-1: the dashboard opens on P1 with a way to enter a wallet address."""
    html = client_with().get("/leaderboard").text
    assert 'role="search"' in html and 'name="address"' in html


def test_searching_a_stored_wallet_from_the_leaderboard_opens_its_page():
    response = client_with().get(f"/leaderboard?address={W}", follow_redirects=False)
    assert response.status_code == 303
    assert response.headers["location"] == f"/wallet/{W}?window=all"


def test_search_ignores_case_and_surrounding_spaces():
    """Hex addresses are the same in upper or lower case."""
    response = client_with().get(f"/leaderboard?address=%20{W.upper().replace('0X', '0x')}%20", follow_redirects=False)
    assert response.headers["location"] == f"/wallet/{W}?window=all"


def test_searching_from_the_wallet_page_opens_the_other_wallet():
    response = client_with().get(f"/wallet?address={A['Y']}&current={W}", follow_redirects=False)
    assert response.status_code == 303
    assert response.headers["location"] == f"/wallet/{A['Y']}?window=all"


# --- FR-10 and #36: malformed or unknown addresses get a clear message, not an error ---


@pytest.mark.parametrize("bad", ["hello", "0x123", "0x" + "g" * 40, W + "0", W[2:]])
def test_malformed_address_on_the_leaderboard_stays_on_the_leaderboard_with_a_message(bad):
    response = client_with().get(f"/leaderboard?address={bad}")
    assert response.status_code == 400
    assert "Trader leaderboard</h1>" in response.text  # still the leaderboard, table and all
    assert f"“{bad}” is not a wallet address" in response.text
    assert "detail" not in response.text  # not a JSON error


def test_unknown_address_on_the_leaderboard_stays_with_a_message():
    response = client_with().get(f"/leaderboard?address={NOBODY}")
    assert response.status_code == 404
    assert "Trader leaderboard</h1>" in response.text
    assert f"No stored results for wallet {NOBODY} in all trades up to the as of time." in response.text


def test_malformed_search_on_a_wallet_page_stays_on_that_wallets_page():
    """FR-10: "stay on the current page": the wallet the client was looking at is still shown."""
    response = client_with().get(f"/wallet?address=nope&current={W}")
    assert response.status_code == 400
    assert f"<h1>Wallet {W}</h1>" in response.text
    assert "“nope” is not a wallet address" in response.text


def test_opening_a_malformed_or_unknown_address_directly_shows_a_message_page():
    client = client_with()
    malformed = client.get("/wallet/not-a-wallet")
    assert malformed.status_code == 400
    assert "Wallet lookup</h1>" in malformed.text and "is not a wallet address" in malformed.text
    unknown = client.get(f"/wallet/{NOBODY}")
    assert unknown.status_code == 404
    assert "No stored results for wallet" in unknown.text


def test_entered_text_is_shown_as_text_not_run_as_html():
    html = client_with().get("/leaderboard?address=<script>alert(1)</script>").text
    assert "<script>alert(1)</script>" not in html
    assert "&lt;script&gt;" in html


def test_empty_search_just_shows_the_page():
    assert client_with().get("/leaderboard?address=").status_code == 200
    assert client_with().get(f"/wallet?address=&current={W}").status_code == 200


# --- FR-12, FR-13: open and closed positions, listed separately ---


def test_demo_wallet_w_shows_its_two_closed_positions_from_the_worked_example():
    """FR-12, FR-13 (closed): M1 resolved: A +44.00 and B -50.00, both closed; nothing open."""
    html = client_with(demo_positions()).get(f"/wallet/{W}").text
    closed = section(html, "Closed positions (2)")
    assert "M1_YES" in closed and "44.00" in closed and "market resolved 2026-03-01" in closed
    assert "M2_NO" in closed and "-50.00" in closed and "market resolved 2026-02-21" in closed
    assert "No open positions." in section(html, "Open positions (0)")


def test_closed_positions_add_up_to_the_wallets_realized_pnl():
    """The positions on the page and the wallet's figures agree: 44.00 - 50.00 = -6.00."""
    rows = demo_positions()[W]
    assert sum(row.realized_pnl for row in rows) == next(w for w in spec_example_wallets() if w.wallet == W).realized_pnl


def test_open_position_shows_mark_price_and_unrealized_pnl(
    worked_example_trades, worked_example_resolutions, worked_example_latest_prices
):
    """FR-13 (open): M1 unresolved at T = 2026-02-25: A is open, 30 shares, mark 0.55, unrealized -1.50."""
    trades = [replace(t, wallet=W) for t in worked_example_trades]
    as_of = datetime(2026, 2, 25, tzinfo=timezone.utc)
    positions = rows_from(trades, worked_example_resolutions, as_of, worked_example_latest_prices)
    html = client_with(positions).get(f"/wallet/{W}").text
    opened = section(html, "Open positions (1)")
    assert "M1_YES" in opened and "0.55" in opened and "-1.50" in opened
    assert ">30<" in opened  # shares held
    closed = section(html, "Closed positions (1)")
    assert "M2_NO" in closed and "-50.00" in closed and "M1_YES" not in closed  # listed separately


def test_sold_out_position_says_so():
    """A position closed by selling every share (position spec FR-9) shows "sold out", not a resolution."""
    when = datetime(2026, 1, 1, tzinfo=timezone.utc)
    trades = [
        Trade(W, "M9", "M9_YES", "buy", Decimal("10"), Decimal("0.40"), 1, 0, when),
        Trade(W, "M9", "M9_YES", "sell", Decimal("10"), Decimal("0.50"), 2, 0, when + timedelta(days=3)),
    ]
    html = client_with(rows_from(trades, [], demo_as_of, {})).get(f"/wallet/{W}").text
    closed = section(html, "Closed positions (1)")
    assert "sold out" in closed and "1.00" in closed


def test_incomplete_position_is_flagged():
    when = datetime(2026, 1, 1, tzinfo=timezone.utc)
    trades = [Trade(W, "M8", "M8_YES", "sell", Decimal("5"), Decimal("0.70"), 1, 0, when)]  # sold, never bought
    html = client_with(rows_from(trades, [], demo_as_of, {})).get(f"/wallet/{W}").text
    assert "incomplete" in section(html, "Closed positions (1)")


def test_wallet_without_stored_positions_says_so():
    html = client_with(demo_positions()).get(f"/wallet/{A['Y']}").text  # the spec gives Y no positions
    assert "No positions are stored for this wallet yet." in html


def test_position_rows_need_every_result():
    """A position without its status or PNL is refused, never shown with made up numbers."""
    when = datetime(2026, 1, 1, tzinfo=timezone.utc)
    positions = build_positions([Trade(W, "M1", "M1_YES", "buy", Decimal("1"), Decimal("0.5"), 1, 0, when)], as_of=demo_as_of)
    with pytest.raises(ValueError, match="without a status and PNL"):
        build_position_rows(positions, {}, {}, {}, {})


# --- NFR-2: the page reads stored rows ---


def test_lookup_page_does_not_recompute_positions_or_rankings(monkeypatch):
    client = client_with(demo_positions())  # everything computed here, once

    def must_not_run(*args, **kwargs):
        raise AssertionError("a page request must not recompute")

    for name in ("build_pnl_rankings", "build_roi_rankings"):
        monkeypatch.setattr(leaderboard_results, name, must_not_run)
    import services.wallet_positions as wallet_positions
    monkeypatch.setattr(wallet_positions, "build_position_rows", must_not_run)
    assert client.get(f"/wallet/{W}").status_code == 200
    assert client.get(f"/leaderboard?address={W}", follow_redirects=False).status_code == 303
