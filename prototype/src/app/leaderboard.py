"""Leaderboard page, P1 of the dashboard (#126, #127, #35, dashboard spec FR-2 to FR-7).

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

import sys  # the import path when run as a script
from decimal import ROUND_HALF_UP, Decimal  # round only when displaying (NFR-4)
from pathlib import Path  # find prototype/src and the templates from this file
from typing import Mapping  # the result sets, one per window
from urllib.parse import quote, urlencode  # build the page's links

# Make prototype/src importable when this file is run directly as a script.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # prototype/src

from fastapi import APIRouter, FastAPI, HTTPException, Request  # noqa: E402  the web framework
from fastapi.responses import HTMLResponse, RedirectResponse  # noqa: E402  page and landing redirect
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


def _templates() -> Jinja2Templates:
    """Load the page templates with the display filters; Jinja escapes HTML by default."""
    templates = Jinja2Templates(directory=TEMPLATES_DIR)
    templates.env.filters["money"] = format_money  # {{ value | money }}
    templates.env.filters["percent"] = format_percent  # {{ value | percent }}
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

    @router.get(LEADERBOARD_PATH, response_class=HTMLResponse)
    def leaderboard(
        request: Request,
        sort: str = sort_total_pnl,
        window: str = default_window,
        min_trades: str | None = None,
    ) -> HTMLResponse:
        """Show the column order, window and filter the client picked (FR-2, FR-4 to FR-7)."""
        if sort not in sort_choices:  # reject unknown values instead of guessing
            raise HTTPException(status_code=400, detail=f"sort must be one of {', '.join(sort_choices)}")
        if window not in WINDOW_KEYS:  # only the approved windows, no custom range
            raise HTTPException(status_code=400, detail=f"window must be one of {', '.join(WINDOW_KEYS)}")
        minimum = parse_min_trades(min_trades)  # None when no filter is set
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
                "source_note": source_note,
            },
        )

    @router.get(WALLET_PATH, response_class=HTMLResponse)
    def wallet_lookup(request: Request, address: str, window: str = default_window) -> HTMLResponse:
        """Open one wallet's lookup page from its leaderboard row (#35, dashboard spec FR-8).

        It shows the wallet's stored leaderboard figures for the window. The open
        and closed positions table belongs to the wallet lookup work (#128).
        """
        if window not in WINDOW_KEYS:  # only the approved windows
            raise HTTPException(status_code=400, detail=f"window must be one of {', '.join(WINDOW_KEYS)}")
        results = stored.get(window)  # None when this window has not been computed
        row = results.pnl_row(address) if results is not None else None  # stored figures, never recomputed
        if row is None:  # not in the stored rankings for this window
            raise HTTPException(status_code=404, detail="This wallet is not in the stored leaderboard results for this window.")
        roi_row = results.roi_row(address)  # None when not eligible for the ROI ranking
        return templates.TemplateResponse(
            request,
            "wallet.html",
            {
                "results": results,
                "row": row,
                "roi_row": roi_row,
                "win_rate": results.win_rate(address),
                "window": WINDOWS_BY_KEY[window],
                "back_link": LEADERBOARD_PATH + page_link(sort_total_pnl, window, None),
                "source_note": source_note,
            },
        )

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


def main() -> int:
    """Serve the demo leaderboard on this machine and return a process exit code."""
    import uvicorn  # the server that runs the app

    from app.demo_data import (  # demo rows
        demo_as_of,
        demo_note,
        demo_win_rates,
        demo_window,
        spec_config,
        spec_example_wallets,
    )

    results = build_leaderboard_results(  # once, ahead of any page request
        spec_example_wallets(), spec_config, demo_as_of, demo_window, demo_win_rates
    )
    note = demo_note  # this run shows the demo wallets, so say so on the page
    app = create_app({demo_window: results}, note)  # the other windows show "not computed yet"
    uvicorn.run(app, host="127.0.0.1", port=8000)  # local only, no reload
    return 0  # success


if __name__ == "__main__":
    raise SystemExit(main())
