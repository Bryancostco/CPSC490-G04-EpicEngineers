
from database.rankings_repository import get_current_snapshot_id


def get_wallet_summary(connection, wallet_address):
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
            WHERE SNAPSHOT_ID = %s
              AND WALLET = %s
            """,
            (snapshot_id, wallet_address),
        )

        return cursor.fetchone()

    finally:
        cursor.close()


def get_all_wallet_summaries(connection):
    snapshot_id = get_current_snapshot_id(connection)

    if snapshot_id is None:
        return []

    cursor = connection.cursor()

    try:
        cursor.execute(
            """
            SELECT *
            FROM WALLET_SUMMARIES
            WHERE SNAPSHOT_ID = %s
            ORDER BY TOTAL_PNL DESC
            """,
            (snapshot_id,),
        )

        return cursor.fetchall()

    finally:
        cursor.close()
