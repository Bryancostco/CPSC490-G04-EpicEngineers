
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
            RANKING_TYPE VARCHAR NOT NULL DEFAULT 'PNL',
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

        # Migrate an existing WALLET_RANKINGS table.
        cursor.execute(
            """
            ALTER TABLE WALLET_RANKINGS
            ADD COLUMN IF NOT EXISTS RANKING_TYPE VARCHAR DEFAULT 'PNL'
            """
        )

        # Existing ranking records represent the PNL leaderboard.
        cursor.execute(
            """
            UPDATE WALLET_RANKINGS
            SET RANKING_TYPE = 'PNL'
            WHERE RANKING_TYPE IS NULL
            """
        )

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
    """Write both leaderboards and summaries as one snapshot."""

    if roi_rankings is None:
        roi_rankings = []

    cursor = connection.cursor()

    try:
        cursor.execute("BEGIN")

        # Combine PNL and ROI rankings, preserving their separate ranks.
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
                        ranking.first_trade,
                        str(ranking.realized_pnl),
                        str(ranking.unrealized_pnl),
                    )
                )

        if ranking_rows:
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
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                """,
                ranking_rows,
            )

        # Write all wallet summaries.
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
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                """,
                summary_rows,
            )

        # Publish only after both datasets have been inserted.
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
            WHERE SNAPSHOT_ID = %s
              AND RANKING_TYPE = %s
            ORDER BY RANK ASC
            """,
            (snapshot_id, ranking_type),
        )

        return cursor.fetchall()

    finally:
        cursor.close()
