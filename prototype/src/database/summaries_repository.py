
from decimal import Decimal

from database.rankings_repository import get_current_snapshot_id


def get_wallet_summary(connection, wallet_address):
    """Retrieve one wallet's summary from the latest published snapshot."""

    snapshot_id = get_current_snapshot_id(connection)

    if snapshot_id is None:
        return None

    cursor = connection.cursor()

    try:
        cursor.execute(
            """
            SELECT
                WALLET,
                TOTAL_POSITIONS,
                OPEN_POSITIONS,
                CLOSED_POSITIONS,
                REALIZED_PNL,
                UNREALIZED_PNL,
                TOTAL_PNL,
                TOTAL_VOLUME,
                TOTAL_SPENT,
                INCOMPLETE_POSITIONS
            FROM WALLET_SUMMARIES
            WHERE SNAPSHOT_ID = ?
              AND WALLET = ?
            """,
            (snapshot_id, wallet_address),
        )

        row = cursor.fetchone()

        if row is None:
            return None

        # Financial columns are stored as TEXT.
        decimal_columns = (4, 5, 6, 7, 8)

        return tuple(
            Decimal(value)
            if index in decimal_columns and value is not None
            else value
            for index, value in enumerate(row)
        )

    finally:
        cursor.close()


def get_all_wallet_summaries(connection):
    """Retrieve all wallet summaries from the latest published snapshot."""

    snapshot_id = get_current_snapshot_id(connection)

    if snapshot_id is None:
        return []

    cursor = connection.cursor()

    try:
        cursor.execute(
            """
            SELECT
                WALLET,
                TOTAL_POSITIONS,
                OPEN_POSITIONS,
                CLOSED_POSITIONS,
                REALIZED_PNL,
                UNREALIZED_PNL,
                TOTAL_PNL,
                TOTAL_VOLUME,
                TOTAL_SPENT,
                INCOMPLETE_POSITIONS
            FROM WALLET_SUMMARIES
            WHERE SNAPSHOT_ID = ?
            """,
            (snapshot_id,),
        )

        rows = cursor.fetchall()

        decimal_columns = (4, 5, 6, 7, 8)

        converted_rows = [
            tuple(
                Decimal(value)
                if index in decimal_columns and value is not None
                else value
                for index, value in enumerate(row)
            )
            for row in rows
        ]

        # Sort numerically instead of alphabetically.
        converted_rows.sort(
            key=lambda row: row[6] if row[6] is not None else Decimal("0"),
            reverse=True,
        )

        return converted_rows

    finally:
        cursor.close()
