
import logging

from fastapi import APIRouter, HTTPException

from config.settings import load_settings
from database.snowflake_client import snowflake_connection
from database.rankings_repository import get_all_rankings


logger = logging.getLogger(__name__)

router = APIRouter(
    prefix="/rankings",
    tags=["Rankings"],
)


def format_rankings(rankings):
    """Format database ranking rows into API responses."""

    return {
        "count": len(rankings),
        "rankings": [
            {
                "snapshot_id": row[0],
                "wallet": row[1],
                "rank": row[2],
                "total_pnl": row[3],
                "total_spent": row[4],
                "roi": row[5],
                "first_trade": row[6],
                "realized_pnl": row[7],
                "unrealized_pnl": row[8],
            }
            for row in rankings
        ],
    }


@router.get("/pnl")
def get_pnl_rankings():
    """Retrieve the precomputed PNL leaderboard."""

    try:
        settings = load_settings()

        with snowflake_connection(settings) as connection:
            rankings = get_all_rankings(
                connection,
                "PNL",
            )

        return format_rankings(rankings)

    except Exception as error:
        logger.exception("Failed to retrieve PNL rankings")

        raise HTTPException(
            status_code=500,
            detail="Unable to retrieve PNL rankings.",
        ) from error


@router.get("/roi")
def get_roi_rankings():
    """Retrieve the precomputed ROI leaderboard."""

    try:
        settings = load_settings()

        with snowflake_connection(settings) as connection:
            rankings = get_all_rankings(
                connection,
                "ROI",
            )

        return format_rankings(rankings)

    except Exception as error:
        logger.exception("Failed to retrieve ROI rankings")

        raise HTTPException(
            status_code=500,
            detail="Unable to retrieve ROI rankings.",
        ) from error
