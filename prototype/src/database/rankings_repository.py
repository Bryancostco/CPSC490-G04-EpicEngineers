
from decimal import Decimal


def create_tables(connection):
    """Create persistent tables for precomputed results."""

    statements = [
        """
        CREATE TABLE IF NOT EXISTS SNAPSHOT_RUNS (
            SNAPSHOT_ID VARCHAR NOT NULL,
            AS_OF TIMESTAMP_TZ NOT NULL,
            CREATED_AT TIMESTAMP_TZ NOT NULL,
            STATUS VARCHAR NOT NULL
        )
        """,

        """
        CREATE TABLE IF NOT EXISTS WALLET_RANKINGS (
            SNAPSHOT_ID VARCHAR NOT NULL,
            WALLET VARCHAR NOT NULL,
            RANK NUMBER NOT NULL,
            TOTAL_PNL NUMBER(38,18),
            TOTAL_SPENT NUMBER(38,18),
            ROI NUMBER(38,18),
            FIRST_TRADE TIMESTAMP_TZ,
            REALIZED_PNL NUMBER(38,18),
            UNREALIZED_PNL NUMBER(38,18)
        )
        """,

        """
        CREATE TABLE IF NOT EXISTS WALLET_SUMMARIES (
            SNAPSHOT_ID VARCHAR NOT NULL,
            WALLET VARCHAR NOT NULL,
            TOTAL_POSITIONS NUMBER,
            OPEN_POSITIONS NUMBER,
            CLOSED_POSITIONS NUMBER,
            REALIZED_PNL NUMBER(38,18),
            UNREALIZED_PNL NUMBER(38,18),
            TOTAL_PNL NUMBER(38,18),
            TOTAL_VOLUME NUMBER(38,18),
            TOTAL_SPENT NUMBER(38,18),
            INCOMPLETE_POSITIONS NUMBER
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
):
    """Write rankings and summaries and publish them atomically."""

    cursor = connection.cursor()

    try:
        cursor.execute("BEGIN")

        # Write ranking records.
        ranking_rows = [
            (
                snapshot_id,
                r.wallet,
                r.rank,
                str(r.total_pnl),
                str(r.total_spent),
                str(r.roi) if r.roi is not None else None,
                r.first_trade,
                str(r.realized_pnl),
                str(r.unrealized_pnl),
            )
            for r in rankings
        ]

        if ranking_rows:
            cursor.executemany(
                """
                INSERT INTO WALLET_RANKINGS (
                    SNAPSHOT_ID,
                    WALLET,
                    RANK,
                    TOTAL_PNL,
                    TOTAL_SPENT,
                    ROI,
                    FIRST_TRADE,
                    REALIZED_PNL,
                    UNREALIZED_PNL
                )
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
                """,
                ranking_rows,
            )

        # Write wallet summary records.
        summary_rows = [
            (
                snapshot_id,
                s.wallet,
                s.total_positions,
                s.open_positions,
                s.closed_positions,
                str(s.realized_pnl),
                str(s.unrealized_pnl),
                str(s.total_pnl),
                str(s.total_volume),
                str(s.total_spent),
                s.incomplete_positions,
            )
            for s in summaries.values()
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
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                """,
                summary_rows,
            )

        # Publish only after both datasets are inserted.
        cursor.execute(
            """
            INSERT INTO SNAPSHOT_RUNS (
                SNAPSHOT_ID,
                AS_OF,
                CREATED_AT,
                STATUS
            )
            VALUES (%s, %s, CURRENT_TIMESTAMP(), 'PUBLISHED')
            """,
            (snapshot_id, as_of),
        )

        connection.commit()

    except Exception:
        connection.rollback()
        raise

    finally:
        cursor.close()


def get_current_snapshot_id(connection):
    cursor = connection.cursor()

    try:
        cursor.execute(
            """
            SELECT SNAPSHOT_ID
            FROM SNAPSHOT_RUNS
            WHERE STATUS = 'PUBLISHED'
            ORDER BY CREATED_AT DESC
            LIMIT 1
            """
        )

        row = cursor.fetchone()

        return row[0] if row else None

    finally:
        cursor.close()


def get_all_rankings(connection):
    snapshot_id = get_current_snapshot_id(connection)

    if snapshot_id is None:
        return []

    cursor = connection.cursor()

    try:
        cursor.execute(
            """
            SELECT *
            FROM WALLET_RANKINGS
            WHERE SNAPSHOT_ID = %s
            ORDER BY RANK ASC
            """,
            (snapshot_id,),
        )

        return cursor.fetchall()

    finally:
        cursor.close()
