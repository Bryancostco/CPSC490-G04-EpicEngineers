
import logging

from fastapi import APIRouter, HTTPException

from database.sqlite_client import get_connection
from database.summaries_repository import get_wallet_summary


logger = logging.getLogger(__name__)

router = APIRouter(
    prefix="/wallets",
    tags=["Wallets"],
)


@router.get("/{wallet_address}")
def get_wallet(wallet_address: str):
    """Return the latest precomputed summary for a wallet from SQLite."""

    connection = None

    try:
        connection = get_connection()

        summary = get_wallet_summary(
            connection,
            wallet_address,
        )

        if summary is None:
            raise HTTPException(
                status_code=404,
                detail="Wallet not found.",
            )

        return {
            "wallet": summary[0],
            "total_positions": summary[1],
            "open_positions": summary[2],
            "closed_positions": summary[3],
            "realized_pnl": summary[4],
            "unrealized_pnl": summary[5],
            "total_pnl": summary[6],
            "total_volume": summary[7],
            "total_spent": summary[8],
            "incomplete_positions": summary[9],
        }

    except HTTPException:
        raise

    except Exception as error:
        logger.exception("Failed to retrieve wallet summary")

        raise HTTPException(
            status_code=500,
            detail="Unable to retrieve wallet summary.",
        ) from error

    finally:
        if connection is not None:
            connection.close()
