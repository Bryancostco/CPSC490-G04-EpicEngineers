
from fastapi import APIRouter, HTTPException

from config.settings import load_settings
from database.snowflake_client import snowflake_connection
from database.summaries_repository import get_wallet_summary


router = APIRouter(
    prefix="/wallets",
    tags=["Wallets"],
)


@router.get("/{wallet_address}")
def get_wallet(wallet_address: str):
    """Return the latest precomputed summary for a wallet."""

    try:
        settings = load_settings()

        with snowflake_connection(settings) as connection:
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
        raise HTTPException(
            status_code=500,
            detail="Unable to retrieve wallet summary.",
        ) from error
