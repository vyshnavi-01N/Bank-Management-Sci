import sqlite3
from pathlib import Path

# Path to bank.db in the root bank_api/ folder
BASE_DIR = Path(__file__).resolve().parent.parent
DB_PATH = BASE_DIR / "bank.db"
SQL_DIR = Path(__file__).resolve().parent / "sql"


def get_connection() -> sqlite3.Connection:
    """Opens a SQLite connection with Row factory and Foreign Keys enabled."""
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row  # Lets us access columns by name like row["name"]
    conn.execute("PRAGMA foreign_keys = ON;")  # Enforces foreign key rules on every connection
    return conn


def get_db():
    """FastAPI dependency: yields a DB connection and closes it automatically afterward."""
    conn = get_connection()
    try:
        yield conn
    finally:
        conn.close()


def init_db():
    """Runs schema.sql and seed.sql on startup to create tables, triggers, and sample data."""
    conn = get_connection()
    try:
        schema_sql = (SQL_DIR / "schema.sql").read_text(encoding="utf-8")
        conn.executescript(schema_sql)

        # Only seed sample data if branches table is currently empty
        count = conn.execute("SELECT COUNT(*) FROM branches").fetchone()[0]
        if count == 0:
            seed_sql = (SQL_DIR / "seed.sql").read_text(encoding="utf-8")
            conn.executescript(seed_sql)

        conn.commit()
    finally:
        conn.close()