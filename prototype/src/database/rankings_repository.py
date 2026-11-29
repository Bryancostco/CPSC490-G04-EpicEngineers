
import sqlite3
from decimal import Decimal


def create_tables(connection):
    """Create persistent SQLite tables for precomputed results."""

    statements = [
        """
        CREATE TABLE IF NOT EXISTS SNAPSHOT_RUNS (
            SNAPSHOT_ID TEXT NOT NULL PRIMARY KEY,
            AS_OF TEXT NOT NULL,
            CREATED_AT TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            STATUS TEXT NOT NULL
        )
        """,
        """
        CREATE TABLE IF NOT EXISTS WALLET_RANKINGS (
            SNAPSHOT_ID TEXT NOT NULL,
            WALLET TEXT NOT NULL,
            RANKING_TYPE TEXT NOT NULL DEFAULT 'PNL',
            RANK INTEGER NOT NULL,
            TOTAL_PNL TEXT,
            TOTAL_SPENT TEXT,
            ROI TEXT,
            FIRST_TRADE TEXT,
            REALIZED_PNL TEXT,
            UNREALIZED_PNL TEXT,
            PRIMARY KEY (SNAPSHOT_ID, WALLET, RANKING_TYPE)
        )
        """,
        """
        CREATE TABLE IF NOT EXISTS WALLET_SUMMARIES (
            SNAPSHOT_ID TEXT NOT NULL,
            WALLET TEXT NOT NULL,
            TOTAL_POSITIONS INTEGER,
            OPEN_POSITIONS INTEGER,
            CLOSED_POSITIONS INTEGER,
            REALIZED_PNL TEXT,
            UNREALIZED_PNL TEXT,
            TOTAL_PNL TEXT,
            TOTAL_VOLUME TEXT,
            TOTAL_SPENT TEXT,
            INCOMPLETE_POSITIONS INTEGER,
            PRIMARY KEY (SNAPSHOT_ID, WALLET)
        )
        """,
    ]

    cursor = connection.cursor()

    try:
        for statement in statements:
            cursor.execute(statement)

    finally:
        cursor.close()


def publish_snapshot(
    connection,
    snapshot_id,
    as_of,
    rankings,
    summaries,
    roi_rankings=None,
):
    """Write both leaderboards and summaries as one atomic snapshot."""

    if roi_rankings is None:
        roi_rankings = []

    try:
        cursor = connection.cursor()

        ranking_rows = []

        for ranking_type, ranking_list in (
            ("PNL", rankings),
            ("ROI", roi_rankings),
        ):
            for ranking in ranking_list:
                ranking_rows.append(
                    (
                        snapshot_id,
                        ranking.wallet,
                        ranking_type,
                        ranking.rank,
                        str(ranking.total_pnl),
                        str(ranking.total_spent),
                        (
                            str(ranking.roi)
                            if ranking.roi is not None
                            else None
                        ),
                        (
                            str(ranking.first_trade)
                            if ranking.first_trade is not None
                            else None
                        ),
                        str(ranking.realized_pnl),
                        str(ranking.unrealized_pnl),
                    )
                )

        cursor.executemany(
            """
            INSERT INTO WALLET_RANKINGS (
                SNAPSHOT_ID,
                WALLET,
                RANKING_TYPE,
                RANK,
                TOTAL_PNL,
                TOTAL_SPENT,
                ROI,
                FIRST_TRADE,
                REALIZED_PNL,
                UNREALIZED_PNL
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            ranking_rows,
        ) if ranking_rows else None

        summary_rows = [
            (
                snapshot_id,
                summary.wallet,
                summary.total_positions,
                summary.open_positions,
                summary.closed_positions,
                str(summary.realized_pnl),
                str(summary.unrealized_pnl),
                str(summary.total_pnl),
                str(summary.total_volume),
                str(summary.total_spent),
                summary.incomplete_positions,
            )
            for summary in summaries.values()
        ]

        if summary_rows:
            cursor.executemany(
                """
                INSERT INTO WALLET_SUMMARIES (
                    SNAPSHOT_ID,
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
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                summary_rows,
            )

        cursor.execute(
            """
            INSERT INTO SNAPSHOT_RUNS (
                SNAPSHOT_ID,
                AS_OF,
                STATUS
            )
            VALUES (?, ?, 'PUBLISHED')
            """,
            (snapshot_id, str(as_of)),
        )

        connection.commit()

    except Exception:
        connection.rollback()
        raise


def get_current_snapshot_id(connection):
    cursor = connection.cursor()

    try:
        cursor.execute(
            """
            SELECT SNAPSHOT_ID
            FROM SNAPSHOT_RUNS
            WHERE STATUS = 'PUBLISHED'
            ORDER BY CREATED_AT DESC, SNAPSHOT_ID DESC
            LIMIT 1
            """
        )

        row = cursor.fetchone()
        return row[0] if row else None

    finally:
        cursor.close()


def get_all_rankings(connection, ranking_type="PNL"):
    """Retrieve one precomputed leaderboard."""

    ranking_type = ranking_type.upper()

    if ranking_type not in ("PNL", "ROI"):
        raise ValueError("ranking_type must be PNL or ROI")

    snapshot_id = get_current_snapshot_id(connection)

    if snapshot_id is None:
        return []

    cursor = connection.cursor()

    try:
        cursor.execute(
            """
            SELECT
                SNAPSHOT_ID,
                WALLET,
                RANK,
                TOTAL_PNL,
                TOTAL_SPENT,
                ROI,
                FIRST_TRADE,
                REALIZED_PNL,
                UNREALIZED_PNL
            FROM WALLET_RANKINGS
            WHERE SNAPSHOT_ID = ?
              AND RANKING_TYPE = ?
            ORDER BY RANK ASC
            """,
            (snapshot_id, ranking_type),
        )

        rows = cursor.fetchall()

        # Convert financial TEXT values back into Decimal.
        decimal_columns = (3, 4, 5, 7, 8)

        return [
            tuple(
                Decimal(value)
                if index in decimal_columns and value is not None
                else value
                for index, value in enumerate(row)
            )
            for row in rows
        ]

    finally:
        cursor.close()
