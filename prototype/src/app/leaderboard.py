"""Leaderboard page, P1 of the dashboard (#126, dashboard spec FR-2 to FR-5).

Run from prototype/:  python src/app/leaderboard.py
Opens the page on http://127.0.0.1:5000/ with the demo wallets from the ranking
spec's worked example. The page only reads precomputed results (NFR-2); it
never recomputes PNL or rankings when a page is requested.
"""
from __future__ import annotations  # allow modern type hints

import sys  # the import path when run as a script
from decimal import ROUND_HALF_UP, Decimal  # round only when displaying (NFR-4)
from pathlib import Path  # find prototype/src from this file

# Make prototype/src importable when this file is run directly as a script.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # prototype/src

from flask import Flask, abort, render_template, request  # noqa: E402  the web framework

from services.leaderboard_results import LeaderboardResults, build_leaderboard_results  # noqa: E402

CENT = Decimal("0.01")  # money is shown to the cent
HUNDRED = Decimal("100")  # ROI is shown as a percentage
EMPTY = "—"  # shown when a figure has nothing to divide, never as zero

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


def create_app(results: LeaderboardResults, source_note: str | None = None) -> Flask:
    """Build the web app around results that were computed ahead of time.

    source_note is an optional line shown under the table, such as a demo data warning.
    """
    app = Flask(__name__)  # templates are in src/app/templates
    app.jinja_env.filters["money"] = format_money  # {{ value | money }}
    app.jinja_env.filters["percent"] = format_percent  # {{ value | percent }}

    @app.get("/")
    def leaderboard() -> str:
        """Show the ranking the client picked; total PNL is the default (FR-2)."""
        sort = request.args.get("sort", sort_total_pnl)  # which ranking to show
        if sort not in sort_choices:  # reject unknown values instead of guessing
            abort(400, description="sort must be total_pnl or roi")
        rows = results.pnl_ranking if sort == sort_total_pnl else results.roi_ranking  # FR-4, FR-5
        return render_template(
            "leaderboard.html",
            rows=rows,
            sort=sort,
            as_of=results.as_of,
            config=results.config,
            sort_total_pnl=sort_total_pnl,
            sort_roi=sort_roi,
            source_note=source_note,
        )

    return app


def main() -> int:
    """Serve the demo leaderboard on this machine and return a process exit code."""
    from app.demo_data import demo_as_of, demo_note, spec_config, spec_example_wallets  # demo rows

    results = build_leaderboard_results(spec_example_wallets(), spec_config, demo_as_of)  # once
    note = demo_note  # this run shows the demo wallets, so say so on the page
    create_app(results, note).run(host="127.0.0.1", port=5000)  # local only, no debug server
    return 0  # success


if __name__ == "__main__":
    raise SystemExit(main())
