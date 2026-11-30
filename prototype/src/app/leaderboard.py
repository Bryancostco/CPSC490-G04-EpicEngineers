"""Leaderboard page P1 and wallet lookup page P2 of the dashboard (#126, #127, #35, #128).

Dashboard spec FR-1 to FR-13: the leaderboard (FR-2 to FR-8) and the wallet
lookup page with its search and its open and closed positions (FR-9 to FR-13).

Run from prototype/:  python src/app/leaderboard.py
Opens the page on http://127.0.0.1:8000/leaderboard with the demo wallets from
the ranking spec's worked example. The page only reads precomputed results
(NFR-2); it never recomputes PNL or rankings when a page is requested.

The client picks a column to sort by (?sort=total_pnl, roi, realized_pnl,
unrealized_pnl, win_rate or wallet), a time window (?window=7d, 30d, 90d or
all, the windows in dashboard-questions.md §4 item 4), and optionally a
minimum number of trades (?min_trades=N, #35's filter).
The page holds one precomputed result set per window; a window with no result
set says so instead of computing one.

The page is a FastAPI router, so it can be included in the results API app of
#130 (`app.include_router(create_router(results))`) and served next to its
JSON endpoints. It lives at /leaderboard so it does not clash with that app's /.
"""
from __future__ import annotations  # allow modern type hints

import re  # check the shape of a wallet address
import sys  # the import path when run as a script
from decimal import ROUND_HALF_UP, Decimal  # round only when displaying (NFR-4)
from pathlib import Path  # find prototype/src and the templates from this file
from typing import Mapping  # the result sets, one per window
from urllib.parse import quote, urlencode  # build the page's links

# Make prototype/src importable when this file is run directly as a script.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # prototype/src

from fastapi import APIRouter, FastAPI, HTTPException, Request  # noqa: E402  the web framework
from fastapi.responses import HTMLResponse, RedirectResponse  # noqa: E402  pages and redirects
from fastapi.templating import Jinja2Templates  # noqa: E402  server rendered Jinja pages

from services.leaderboard_results import (  # noqa: E402  stored results and the approved windows
    SORT_KEYS,
    SORT_ROI,
    SORT_TOTAL_PNL,
    WINDOW_KEYS,
    WINDOWS,
    WINDOWS_BY_KEY,
    LeaderboardResults,
    build_leaderboard_results,
)

CENT = Decimal("0.01")  # money is shown to the cent
HUNDRED = Decimal("100")  # ROI is shown as a percentage
EMPTY = "—"  # shown when a figure has nothing to divide, never as zero
TEMPLATES_DIR = Path(__file__).resolve().parent / "templates"  # src/app/templates
LEADERBOARD_PATH = "/leaderboard"  # where the page is served
WALLET_PATH = "/wallet/{address}"  # one wallet's lookup page, opened from a leaderboard row (#35)
WALLET_SEARCH_PATH = "/wallet"  # the lookup page's own search box submits here (#128)

# A Polygon wallet address: 0x and 40 hexadecimal characters (dashboard spec FR-10).
ADDRESS_PATTERN = re.compile(r"0x[0-9a-fA-F]{40}")
MALFORMED_MESSAGE = (
    "“{entered}” is not a wallet address. A wallet address starts with 0x "
    "followed by 40 characters from 0 to 9 and a to f."
)
NOT_FOUND_MESSAGE = "No stored results for wallet {entered} in {window}."

# The sort choices on the page. Total PNL and ROI show the two rankings (FR-4, FR-5);
# the other columns reorder the PNL ranking's wallets (#35).
sort_total_pnl = SORT_TOTAL_PNL
sort_roi = SORT_ROI
sort_choices = SORT_KEYS  # anything else is rejected

# The table's columns: heading and the sort key its heading links to.
COLUMNS = (
    ("Rank", sort_total_pnl),  # rank order is the PNL ranking
    ("Wallet", "wallet"),
    ("Realized PNL (USD)", "realized_pnl"),
    ("Unrealized PNL (USD)", "unrealized_pnl"),
    ("Total PNL (USD)", sort_total_pnl),
    ("ROI", sort_roi),
    ("Win rate", "win_rate"),
)

# Shown when no window is picked. dashboard spec OQ-2 asks Erel for the default window;
# all-time is a placeholder until it is answered.
default_window = "all"


def format_money(value: Decimal | None) -> str:
    """Show a USD figure to the cent with thousands separators; rounding happens only here."""
    if value is None:  # nothing to show
        return EMPTY
    return f"{value.quantize(CENT, rounding=ROUND_HALF_UP):,}"  # half up, as the ranking specs round


def format_percent(value: Decimal | None) -> str:
    """Show a ratio such as 0.2 as 20.00%; an empty ROI stays empty, never zero."""
    if value is None:  # trader-ranking.md FR-18: empty is not zero
        return EMPTY
    return f"{(value * HUNDRED).quantize(CENT, rounding=ROUND_HALF_UP)}%"  # two decimals


def format_price(value: Decimal | None) -> str:
    """Show a price per share to four decimals, as the ranking spec does (0.3429); empty stays empty."""
    if value is None:  # trader-ranking.md FR-18: no buys, nothing to divide
        return EMPTY
    return str(value.quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP))


def format_days(value: Decimal | None) -> str:
    """Show a number of days to one decimal; empty stays empty, never 0 days."""
    if value is None:  # trader-ranking.md FR-18: nothing to average
        return EMPTY
    return f"{value.quantize(Decimal('0.1'), rounding=ROUND_HALF_UP)} days"


def _templates() -> Jinja2Templates:
    """Load the page templates with the display filters; Jinja escapes HTML by default."""
    templates = Jinja2Templates(directory=TEMPLATES_DIR)
    templates.env.filters["money"] = format_money  # {{ value | money }}
    templates.env.filters["percent"] = format_percent  # {{ value | percent }}
    templates.env.filters["price"] = format_price  # {{ value | price }}
    templates.env.filters["days"] = format_days  # {{ value | days }}
    return templates


def _check_result_sets(results_by_window: Mapping[str, LeaderboardResults]) -> dict[str, LeaderboardResults]:
    """Refuse result sets filed under an unknown window or under another window's key."""
    for key, results in results_by_window.items():
        if key not in WINDOW_KEYS:  # only the approved windows (dashboard-questions.md §4 item 4)
            raise ValueError(f"unknown window {key!r}; windows are {', '.join(WINDOW_KEYS)}")
        if results.window != key:  # a 30d result set shown as 7d would mislabel every figure
            raise ValueError(f"result set for window {results.window!r} was filed under {key!r}")
    return dict(results_by_window)  # a private copy, so a later change by the caller is not served


def parse_min_trades(value: str | None) -> int | None:
    """Read ?min_trades=: blank means no filter; anything but a whole number from 0 up is refused."""
    if value is None or value.strip() == "":  # the box left empty
        return None
    text = value.strip()
    if not text.isdigit():  # not a whole number from 0 up (rejects -1, 2.5, abc)
        raise HTTPException(status_code=400, detail="min_trades must be a whole number of 0 or more")
    return int(text)


def normalize_address(entered: str) -> str | None:
    """Return the address in lower case if it is shaped like a wallet address, else None (FR-10)."""
    text = entered.strip()
    return text.lower() if ADDRESS_PATTERN.fullmatch(text) else None


def wallet_link(address: str, window: str) -> str:
    """Return the lookup page address for a wallet, in the window the client is looking at."""
    return WALLET_PATH.format(address=quote(address, safe="")) + "?" + urlencode({"window": window})


def page_link(sort: str, window: str, min_trades: int | None) -> str:
    """Return the page address for these choices, so each link keeps the other two."""
    params = {"sort": sort, "window": window}
    if min_trades is not None:
        params["min_trades"] = min_trades
    return "?" + urlencode(params)


def create_router(
    results_by_window: Mapping[str, LeaderboardResults],
    source_note: str | None = None,
) -> APIRouter:
    """Build the leaderboard page around result sets that were computed ahead of time.

    results_by_window maps a window key (7d, 30d, 90d, all) to its result set; a
    window may be missing, and the page then says it has not been computed.
    source_note is an optional line shown under the table, such as a demo data warning.
    """
    stored = _check_result_sets(results_by_window)
    templates = _templates()
    router = APIRouter(tags=["Dashboard pages"])

    def find_wallet(entered: str, window: str) -> tuple[str | None, str | None, int]:
        """Look up an entered address: (address, None, 200) if stored, else (None, message, status code)."""
        address = normalize_address(entered)
        if address is None:  # FR-10 and #36: a clear message, not an error page
            return None, MALFORMED_MESSAGE.format(entered=entered.strip()), 400
        results = stored.get(window)
        if results is None or results.pnl_row(address) is None:  # well formed but not in the stored results
            return None, NOT_FOUND_MESSAGE.format(entered=address, window=WINDOWS_BY_KEY[window].description), 404
        return address, None, 200

    def check_window(window: str) -> None:
        if window not in WINDOW_KEYS:  # only the approved windows, no custom range
            raise HTTPException(status_code=400, detail=f"window must be one of {', '.join(WINDOW_KEYS)}")

    def render_leaderboard(request, sort, window, minimum, search_message=None, entered="", status_code=200):
        results = stored.get(window)  # None when this window has not been computed
        rows = ()  # nothing to list until the window has results
        if results is not None:
            rows = results.orderings[sort]  # built ahead of time, never sorted here (NFR-2)
            if minimum is not None:  # FR-7: only the wallets with enough trades in this window
                rows = tuple(row for row in rows if row.trade_count >= minimum)
        return templates.TemplateResponse(
            request,
            "leaderboard.html",
            {
                "results": results,
                "rows": rows,
                "sort": sort,
                "window": WINDOWS_BY_KEY[window],
                "windows": WINDOWS,
                "sort_total_pnl": sort_total_pnl,
                "sort_roi": sort_roi,
                "min_trades": minimum,
                "columns": COLUMNS,
                "link": lambda **changes: page_link(
                    changes.get("sort", sort), changes.get("window", window), changes.get("min_trades", minimum)
                ),
                "wallet_link": lambda address: wallet_link(address, window),
                "search_message": search_message,
                "entered": entered,
                "source_note": source_note,
            },
            status_code=status_code,
        )

    def render_wallet(request, window, address=None, search_message=None, entered="", status_code=200):
        results = stored.get(window)
        row = results.pnl_row(address) if (results is not None and address) else None
        positions = results.positions_for(address) if row is not None else None
        return templates.TemplateResponse(
            request,
            "wallet.html",
            {
                "results": results,
                "row": row,
                "roi_row": results.roi_row(address) if row is not None else None,
                "win_rate": results.win_rate(address) if row is not None else None,
                "behavior": results.behavior_for(address) if row is not None else None,
                "positions": positions,
                "open_positions": tuple(p for p in positions or () if p.is_open),
                "closed_positions": tuple(p for p in positions or () if not p.is_open),
                "window": WINDOWS_BY_KEY[window],
                "search_path": WALLET_SEARCH_PATH,
                "search_message": search_message,
                "entered": entered,
                "back_link": LEADERBOARD_PATH + page_link(sort_total_pnl, window, None),
                "source_note": source_note,
            },
            status_code=status_code,
        )

    @router.get(LEADERBOARD_PATH, response_class=HTMLResponse)
    def leaderboard(
        request: Request,
        sort: str = sort_total_pnl,
        window: str = default_window,
        min_trades: str | None = None,
        address: str | None = None,
    ):
        """Show the column order, window and filter the client picked (FR-2, FR-4 to FR-7).

        With ?address=, it is the dashboard's wallet search (FR-1, FR-9): a stored
        wallet opens its lookup page; anything else keeps the client on this page
        with a message (FR-10).
        """
        if sort not in sort_choices:  # reject unknown values instead of guessing
            raise HTTPException(status_code=400, detail=f"sort must be one of {', '.join(sort_choices)}")
        check_window(window)
        minimum = parse_min_trades(min_trades)  # None when no filter is set
        if address is not None and address.strip():  # the search box was used
            found, message, status_code = find_wallet(address, window)
            if found is not None:  # FR-9: open the wallet's page
                return RedirectResponse(wallet_link(found, window), status_code=303)
            return render_leaderboard(request, sort, window, minimum, message, address.strip(), status_code)
        return render_leaderboard(request, sort, window, minimum)

    @router.get(WALLET_SEARCH_PATH, response_class=HTMLResponse)
    def wallet_search(request: Request, address: str = "", window: str = default_window, current: str = ""):
        """The lookup page's own search box (FR-9, FR-10): open the entered wallet, or stay with a message."""
        check_window(window)
        if not address.strip():  # nothing entered: stay where the client was
            return render_wallet(request, window, normalize_address(current))
        found, message, status_code = find_wallet(address, window)
        if found is not None:
            return RedirectResponse(wallet_link(found, window), status_code=303)
        return render_wallet(request, window, normalize_address(current), message, address.strip(), status_code)

    @router.get(WALLET_PATH, response_class=HTMLResponse)
    def wallet_lookup(request: Request, address: str, window: str = default_window):
        """One wallet's lookup page (FR-8, FR-9, FR-12, FR-13): stored figures and open and closed positions.

        An address that is malformed or not stored shows the search box with a
        clear message instead of an error page (#36).
        """
        check_window(window)
        found, message, status_code = find_wallet(address, window)
        if found is None:
            return render_wallet(request, window, None, message, address, status_code)
        return render_wallet(request, window, found)

    return router


def create_app(
    results_by_window: Mapping[str, LeaderboardResults],
    source_note: str | None = None,
) -> FastAPI:
    """Build a standalone app that serves only the leaderboard page; / opens it."""
    app = FastAPI(title="Trader leaderboard", docs_url=None, redoc_url=None)  # a page, not an API
    app.include_router(create_router(results_by_window, source_note))

    @app.get("/", include_in_schema=False)
    def landing() -> RedirectResponse:
        """The dashboard opens on the leaderboard (docs/design/dashboard-flow.md)."""
        return RedirectResponse(LEADERBOARD_PATH)

    return app


def main(argv: list[str] | None = None) -> int:
    """Serve the dashboard on this machine and return a process exit code.

    By default it runs on the synthetic demo dataset (#196), with all four
    windows computed. --spec runs on the ranking spec's five worked example
    wallets instead, as before.
    """
    import argparse  # --spec

    import uvicorn  # the server that runs the app

    parser = argparse.ArgumentParser(description="Serve the dashboard pages on this machine.")
    parser.add_argument("--spec", action="store_true", help="show the ranking spec's five example wallets instead of the demo dataset")
    args = parser.parse_args(argv)

    from app import demo_data

    if args.spec:  # the five worked example wallets, all-time only
        results = build_leaderboard_results(  # once, ahead of any page request
            demo_data.spec_example_wallets(), demo_data.spec_config, demo_data.demo_as_of, demo_data.demo_window,
            demo_data.demo_win_rates, demo_data.demo_positions(), demo_data.demo_behavior(),
        )
        app = create_app({demo_data.demo_window: results}, demo_data.demo_note)
    else:  # the synthetic demo dataset, every window
        app = create_app(demo_data.demo_dataset_results(), demo_data.dataset_note)
    uvicorn.run(app, host="127.0.0.1", port=8000)  # local only, no reload
    return 0  # success


if __name__ == "__main__":
    raise SystemExit(main())
