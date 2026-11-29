
import logging

from fastapi import APIRouter, HTTPException

from database.sqlite_client import get_connection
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


def retrieve_rankings(ranking_type):
    """Retrieve precomputed rankings from SQLite."""

    connection = None

    try:
        connection = get_connection()

        rankings = get_all_rankings(
            connection,
            ranking_type,
        )

        return format_rankings(rankings)

    except Exception as error:
        logger.exception(
            "Failed to retrieve %s rankings from SQLite",
            ranking_type,
        )

        raise HTTPException(
            status_code=500,
            detail=f"Unable to retrieve {ranking_type} rankings.",
        ) from error

    finally:
        if connection is not None:
            connection.close()


@router.get("/pnl")
def get_pnl_rankings():
    """Retrieve the precomputed PNL leaderboard from SQLite."""

    return retrieve_rankings("PNL")


@router.get("/roi")
def get_roi_rankings():
    """Retrieve the precomputed ROI leaderboard from SQLite."""

    return retrieve_rankings("ROI")
