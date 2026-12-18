import sqlite3
from pathlib import Path
from fastapi import APIRouter, Depends, HTTPException, Query
from app.database import get_db

router = APIRouter(prefix="/admin", tags=["Admin"])
SQL_DIR = Path(__file__).resolve().parent.parent / "sql"


@router.post("/add-column", summary="Add pan_number column to customers using ALTER TABLE")
def add_pan_column(db: sqlite3.Connection = Depends(get_db)):
    cols = [row["name"] for row in db.execute("PRAGMA table_info(customers)").fetchall()]
    if "pan_number" in cols:
        return {"message": "Column 'pan_number' already exists on customers table."}

    db.execute("ALTER TABLE customers ADD COLUMN pan_number TEXT")
    db.commit()
    return {"message": "Column 'pan_number' added to customers table successfully."}


@router.post("/indexes", summary="Create additional indexes on customers and accounts")
def create_indexes(db: sqlite3.Connection = Depends(get_db)):
    db.execute("CREATE INDEX IF NOT EXISTS idx_accounts_customer ON accounts(customer_id)")
    db.execute("CREATE INDEX IF NOT EXISTS idx_accounts_branch ON accounts(branch_id)")
    db.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_customers_phone_unique ON customers(phone)")
    db.commit()
    return {"message": "Indexes created successfully."}


@router.get("/query-plan", summary="Inspect SQLite query execution plan using EXPLAIN QUERY PLAN")
def query_plan(
    account_no: int = Query(1001, gt=0),
    db: sqlite3.Connection = Depends(get_db),
):
    rows = db.execute(
        """
        EXPLAIN QUERY PLAN
        SELECT txn_id, txn_type, amount, txn_date
        FROM transactions
        WHERE account_no = ?
        ORDER BY txn_date DESC
        """,
        (account_no,),
    ).fetchall()
    return {
        "query": "SELECT txn_id, txn_type, amount, txn_date FROM transactions WHERE account_no = ? ORDER BY txn_date DESC",
        "plan": [dict(r) for r in rows],
    }


@router.delete("/audit-log", summary="Delete audit_log records older than a given date")
def clear_old_audit_logs(
    before: str = Query(..., description="Cutoff date YYYY-MM-DD (e.g. 2026-01-01)"),
    db: sqlite3.Connection = Depends(get_db),
):
    cursor = db.execute(
        "DELETE FROM audit_log WHERE date(changed_at) < date(?)",
        (before,),
    )
    db.commit()
    return {"message": f"Deleted {cursor.rowcount} audit log row(s) before {before}."}


@router.post("/reset", summary="Drop and recreate the entire database with seed data (Dev only)")
def reset_database(db: sqlite3.Connection = Depends(get_db)):
    try:
        db.execute("PRAGMA foreign_keys = OFF;")
        db.execute("DROP VIEW IF EXISTS account_summary;")
        db.execute("DROP TABLE IF EXISTS audit_log;")
        db.execute("DROP TABLE IF EXISTS transactions;")
        db.execute("DROP TABLE IF EXISTS accounts;")
        db.execute("DROP TABLE IF EXISTS customers;")
        db.execute("DROP TABLE IF EXISTS branches;")
        db.execute("PRAGMA foreign_keys = ON;")

        schema_sql = (SQL_DIR / "schema.sql").read_text(encoding="utf-8")
        db.executescript(schema_sql)

        seed_sql = (SQL_DIR / "seed.sql").read_text(encoding="utf-8")
        db.executescript(seed_sql)
        db.commit()
    except sqlite3.Error as exc:
        db.rollback()
        raise HTTPException(status_code=500, detail=f"Database reset failed: {exc}")

    return {"message": "Database reset and re-seeded successfully."}