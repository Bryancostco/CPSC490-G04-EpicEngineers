"""Leaderboard page, P1 of the dashboard (#126, dashboard spec FR-2 to FR-5).

Run from prototype/:  python src/app/leaderboard.py
Opens the page on http://127.0.0.1:8000/leaderboard with the demo wallets from
the ranking spec's worked example. The page only reads precomputed results
(NFR-2); it never recomputes PNL or rankings when a page is requested.

The page is a FastAPI router, so it can be included in the results API app of
#130 (`app.include_router(create_router(results))`) and served next to its
JSON endpoints. It lives at /leaderboard so it does not clash with that app's /.
"""
from __future__ import annotations  # allow modern type hints

import sys  # the import path when run as a script
from decimal import ROUND_HALF_UP, Decimal  # round only when displaying (NFR-4)
from pathlib import Path  # find prototype/src and the templates from this file

# Make prototype/src importable when this file is run directly as a script.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # prototype/src

from fastapi import APIRouter, FastAPI, HTTPException, Request  # noqa: E402  the web framework
from fastapi.responses import HTMLResponse, RedirectResponse  # noqa: E402  page and landing redirect
from fastapi.templating import Jinja2Templates  # noqa: E402  server rendered Jinja pages

from services.leaderboard_results import LeaderboardResults, build_leaderboard_results  # noqa: E402

CENT = Decimal("0.01")  # money is shown to the cent
HUNDRED = Decimal("100")  # ROI is shown as a percentage
EMPTY = "—"  # shown when a figure has nothing to divide, never as zero
TEMPLATES_DIR = Path(__file__).resolve().parent / "templates"  # src/app/templates
LEADERBOARD_PATH = "/leaderboard"  # where the page is served

# The two sort choices on the page: the ranking each one shows.
sort_total_pnl = "total_pnl"  # FR-4: the PNL ranking
sort_roi = "roi"  # FR-5: the ROI ranking
sort_choices = (sort_total_pnl, sort_roi)  # anything else is rejected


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


def create_router(results: LeaderboardResults, source_note: str | None = None) -> APIRouter:
    """Build the leaderboard page around results that were computed ahead of time.

    source_note is an optional line shown under the table, such as a demo data warning.
    """
    templates = _templates()
    router = APIRouter(tags=["Dashboard pages"])

    @router.get(LEADERBOARD_PATH, response_class=HTMLResponse)
    def leaderboard(request: Request, sort: str = sort_total_pnl) -> HTMLResponse:
        """Show the ranking the client picked; total PNL is the default (FR-2)."""
        if sort not in sort_choices:  # reject unknown values instead of guessing
            raise HTTPException(status_code=400, detail="sort must be total_pnl or roi")
        rows = results.pnl_ranking if sort == sort_total_pnl else results.roi_ranking  # FR-4, FR-5
        return templates.TemplateResponse(
            request,
            "leaderboard.html",
            {
                "rows": rows,
                "sort": sort,
                "as_of": results.as_of,
                "config": results.config,
                "sort_total_pnl": sort_total_pnl,
                "sort_roi": sort_roi,
                "source_note": source_note,
            },
        )

    return router


def create_app(results: LeaderboardResults, source_note: str | None = None) -> FastAPI:
    """Build a standalone app that serves only the leaderboard page; / opens it."""
    app = FastAPI(title="Trader leaderboard", docs_url=None, redoc_url=None)  # a page, not an API
    app.include_router(create_router(results, source_note))

    @app.get("/", include_in_schema=False)
    def landing() -> RedirectResponse:
        """The dashboard opens on the leaderboard (docs/design/dashboard-flow.md)."""
        return RedirectResponse(LEADERBOARD_PATH)

    return app


def main() -> int:
    """Serve the demo leaderboard on this machine and return a process exit code."""
    import uvicorn  # the server that runs the app

    from app.demo_data import demo_as_of, demo_note, spec_config, spec_example_wallets  # demo rows

    results = build_leaderboard_results(spec_example_wallets(), spec_config, demo_as_of)  # once
    note = demo_note  # this run shows the demo wallets, so say so on the page
    uvicorn.run(create_app(results, note), host="127.0.0.1", port=8000)  # local only, no reload
    return 0  # success


if __name__ == "__main__":
    raise SystemExit(main())
