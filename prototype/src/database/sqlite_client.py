
import sqlite3
from pathlib import Path


# Database location: prototype/results.db
DATABASE_PATH = Path(__file__).resolve().parents[2] / "results.db"


def get_connection():
    """Connect to the SQLite results database."""

    connection = sqlite3.connect(
        DATABASE_PATH,
        timeout=30,
    )

    return connection


def initialize_database():
    """Create the results database tables if necessary."""

    from database.rankings_repository import create_tables

    connection = get_connection()

    try:
        create_tables(connection)
        connection.commit()
    finally:
        connection.close()
