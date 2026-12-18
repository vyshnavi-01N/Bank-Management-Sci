import sqlite3
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from app.database import get_db
from app.schemas import (
    AccountCreate,
    AccountOut,
    MoneyRequest,
    StatementOut,
    StatusUpdate,
    TxnType,
)

router = APIRouter(prefix="/accounts", tags=["Accounts & Statements"])


def _fetch_account_with_customer(db: sqlite3.Connection, account_no: int) -> dict:
    row = db.execute(
        """
        SELECT
            a.account_no, a.customer_id, a.branch_id, a.account_type,
            a.balance, a.status, a.opened_on,
            c.name AS c_name, c.email AS c_email, c.phone AS c_phone,
            c.city AS c_city, c.dob AS c_dob, c.created_at AS c_created_at
        FROM accounts a
        INNER JOIN customers c ON a.customer_id = c.customer_id
        WHERE a.account_no = ?
        """,
        (account_no,),
    ).fetchone()

    if not row:
        raise HTTPException(status_code=404, detail=f"Account {account_no} not found")

    return {
        "account_no": row["account_no"],
        "customer_id": row["customer_id"],
        "branch_id": row["branch_id"],
        "account_type": row["account_type"],
        "balance": row["balance"],
        "status": row["status"],
        "opened_on": row["opened_on"],
        "customer": {
            "customer_id": row["customer_id"],
            "name": row["c_name"],
            "email": row["c_email"],
            "phone": row["c_phone"],
            "city": row["c_city"],
            "dob": row["c_dob"],
            "created_at": row["c_created_at"],
        },
    }


@router.post("", response_model=AccountOut, status_code=status.HTTP_201_CREATED, summary="Open a new account")
def open_account(account: AccountCreate, db: sqlite3.Connection = Depends(get_db)):
    try:
        db.execute("BEGIN")
        if account.account_no is not None:
            cursor = db.execute(
                """
                INSERT INTO accounts (account_no, customer_id, branch_id, account_type, balance)
                VALUES (?, ?, ?, ?, ?)
                """,
                (
                    account.account_no,
                    account.customer_id,
                    account.branch_id,
                    account.account_type.value,
                    account.opening_deposit,
                ),
            )
            acc_no = account.account_no
        else:
            cursor = db.execute(
                """
                INSERT INTO accounts (customer_id, branch_id, account_type, balance)
                VALUES (?, ?, ?, ?)
                """,
                (
                    account.customer_id,
                    account.branch_id,
                    account.account_type.value,
                    account.opening_deposit,
                ),
            )
            acc_no = cursor.lastrowid

        if account.opening_deposit > 0:
            db.execute(
                """
                INSERT INTO transactions (account_no, txn_type, amount, description)
                VALUES (?, 'CREDIT', ?, 'Opening deposit')
                """,
                (acc_no, account.opening_deposit),
            )
        db.commit()
    except sqlite3.IntegrityError:
        db.rollback()
        raise

    return _fetch_account_with_customer(db, acc_no)


@router.get("/above-average", summary="Accounts with balance above the bank average")
def above_average_accounts(db: sqlite3.Connection = Depends(get_db)):
    rows = db.execute(
        """
        SELECT account_no, customer_id, branch_id, account_type, balance, status
        FROM accounts
        WHERE balance > (SELECT AVG(balance) FROM accounts)
        ORDER BY balance DESC
        """
    ).fetchall()
    return [dict(r) for r in rows]


@router.get("/inactive", summary="Accounts with no transactions")
def inactive_accounts(db: sqlite3.Connection = Depends(get_db)):
    rows = db.execute(
        """
        SELECT a.*
        FROM accounts a
        WHERE NOT EXISTS (
            SELECT 1 FROM transactions t WHERE t.account_no = a.account_no
        )
        """
    ).fetchall()
    return [dict(r) for r in rows]


@router.get("/{account_no}", summary="Get account details with customer and branch")
def get_account_details(account_no: int, db: sqlite3.Connection = Depends(get_db)):
    row = db.execute(
        """
        SELECT
            a.account_no, a.account_type, a.balance, a.status, a.opened_on,
            c.customer_id, c.name AS customer_name, c.email, c.phone,
            b.branch_id, b.branch_name, b.city AS branch_city
        FROM accounts a
        INNER JOIN customers c ON a.customer_id = c.customer_id
        INNER JOIN branches b ON a.branch_id = b.branch_id
        WHERE a.account_no = ?
        """,
        (account_no,),
    ).fetchone()

    if not row:
        raise HTTPException(status_code=404, detail=f"Account {account_no} not found")

    data = dict(row)
    # Include computed category tier
    bal = data["balance"]
    data["category"] = "Premium" if bal >= 100_000 else ("Regular" if bal >= 10_000 else "Low")
    return data


@router.get("/{account_no}/balance", summary="Check account balance")
def get_balance(account_no: int, db: sqlite3.Connection = Depends(get_db)):
    row = db.execute(
        "SELECT account_no, balance, status FROM accounts WHERE account_no = ?",
        (account_no,),
    ).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail=f"Account {account_no} not found")
    return dict(row)


@router.patch("/{account_no}/status", summary="Freeze, close, or activate an account")
def update_account_status(account_no: int, payload: StatusUpdate, db: sqlite3.Connection = Depends(get_db)):
    existing = db.execute("SELECT account_no FROM accounts WHERE account_no = ?", (account_no,)).fetchone()
    if not existing:
        raise HTTPException(status_code=404, detail=f"Account {account_no} not found")

    db.execute(
        "UPDATE accounts SET status = ? WHERE account_no = ?",
        (payload.status.value, account_no),
    )
    db.commit()
    return {"account_no": account_no, "status": payload.status.value, "message": "Account status updated"}


@router.post("/{account_no}/credit", summary="Deposit money into an account")
def credit_account(account_no: int, req: MoneyRequest, db: sqlite3.Connection = Depends(get_db)):
    acc = db.execute("SELECT balance, status FROM accounts WHERE account_no = ?", (account_no,)).fetchone()
    if not acc:
        raise HTTPException(status_code=404, detail=f"Account {account_no} not found")

    if acc["status"] != "ACTIVE":
        raise HTTPException(status_code=403, detail=f"Account {account_no} is {acc['status']} and cannot be credited")

    try:
        db.execute("BEGIN")
        db.execute(
            "UPDATE accounts SET balance = balance + ? WHERE account_no = ?",
            (req.amount, account_no),
        )
        db.execute(
            """
            INSERT INTO transactions (account_no, txn_type, amount, description)
            VALUES (?, 'CREDIT', ?, ?)
            """,
            (account_no, req.amount, req.description),
        )
        db.commit()
    except sqlite3.DatabaseError as e:
        db.rollback()
        if "Account not active" in str(e):
            raise HTTPException(status_code=403, detail="Account not active")
        raise

    new_bal = db.execute("SELECT balance FROM accounts WHERE account_no = ?", (account_no,)).fetchone()["balance"]
    return {
        "account_no": account_no,
        "txn_type": "CREDIT",
        "amount": req.amount,
        "new_balance": new_bal,
        "message": "Amount credited successfully",
    }


@router.post("/{account_no}/debit", summary="Withdraw money from an account")
def debit_account(account_no: int, req: MoneyRequest, db: sqlite3.Connection = Depends(get_db)):
    acc = db.execute("SELECT balance, status FROM accounts WHERE account_no = ?", (account_no,)).fetchone()
    if not acc:
        raise HTTPException(status_code=404, detail=f"Account {account_no} not found")

    if acc["status"] != "ACTIVE":
        raise HTTPException(status_code=403, detail=f"Account {account_no} is {acc['status']} and cannot be debited")

    if acc["balance"] < req.amount:
        raise HTTPException(
            status_code=400,
            detail=f"Insufficient balance. Available: {acc['balance']}",
        )

    try:
        db.execute("BEGIN")
        db.execute(
            "UPDATE accounts SET balance = balance - ? WHERE account_no = ?",
            (req.amount, account_no),
        )
        db.execute(
            """
            INSERT INTO transactions (account_no, txn_type, amount, description)
            VALUES (?, 'DEBIT', ?, ?)
            """,
            (account_no, req.amount, req.description),
        )
        db.commit()
    except sqlite3.DatabaseError as e:
        db.rollback()
        if "Account not active" in str(e):
            raise HTTPException(status_code=403, detail="Account not active")
        raise HTTPException(status_code=400, detail=str(e))

    new_bal = db.execute("SELECT balance FROM accounts WHERE account_no = ?", (account_no,)).fetchone()["balance"]
    return {
        "account_no": account_no,
        "txn_type": "DEBIT",
        "amount": req.amount,
        "new_balance": new_bal,
        "message": "Amount debited successfully",
    }


@router.get("/{account_no}/statement", response_model=StatementOut, summary="Get account statement with running balance")
def get_statement(
    account_no: int,
    from_date: Optional[str] = Query(None, description="Start date YYYY-MM-DD"),
    to_date: Optional[str] = Query(None, description="End date YYYY-MM-DD"),
    txn_type: Optional[TxnType] = Query(None, description="Filter by CREDIT or DEBIT"),
    limit: int = Query(50, ge=1, le=500),
    db: sqlite3.Connection = Depends(get_db),
):
    header = db.execute(
        """
        SELECT a.account_no, c.name AS customer_name, b.branch_name AS branch
        FROM accounts a
        JOIN customers c ON a.customer_id = c.customer_id
        JOIN branches b ON a.branch_id = b.branch_id
        WHERE a.account_no = ?
        """,
        (account_no,),
    ).fetchone()

    if not header:
        raise HTTPException(status_code=404, detail=f"Account {account_no} not found")

    # Compute running balance across the account's history first, then apply filters
    conditions = ["account_no = ?"]
    params: list = [account_no]

    if from_date and to_date:
        conditions.append("date(txn_date) BETWEEN ? AND ?")
        params.extend([from_date, to_date])
    elif from_date:
        conditions.append("date(txn_date) >= ?")
        params.append(from_date)
    elif to_date:
        conditions.append("date(txn_date) <= ?")
        params.append(to_date)

    if txn_type:
        conditions.append("txn_type = ?")
        params.append(txn_type.value)

    where_clause = " AND ".join(conditions)
    params.append(limit)

    query = f"""
        WITH running_txns AS (
            SELECT
                txn_id,
                account_no,
                txn_date,
                txn_type,
                amount,
                description,
                SUM(CASE WHEN txn_type = 'CREDIT' THEN amount ELSE -amount END)
                    OVER (ORDER BY txn_date ASC, txn_id ASC) AS running_balance
            FROM transactions
            WHERE account_no = ?
        )
        SELECT txn_id, txn_date AS date, txn_type AS type, amount, description, running_balance
        FROM running_txns
        WHERE {where_clause}
        ORDER BY date ASC, txn_id ASC
        LIMIT ?
    """
    rows = db.execute(query, [account_no] + params).fetchall()

    txns = [dict(r) for r in rows]
    total_credit = sum(t["amount"] for t in txns if t["type"] == "CREDIT")
    total_debit = sum(t["amount"] for t in txns if t["type"] == "DEBIT")

    return {
        "account_no": header["account_no"],
        "customer_name": header["customer_name"],
        "branch": header["branch"],
        "transactions": txns,
        "total_credit": total_credit,
        "total_debit": total_debit,
    }


@router.get("/{account_no}/statement/monthly", summary="Monthly credit and debit summary")
def get_monthly_statement(account_no: int, db: sqlite3.Connection = Depends(get_db)):
    exists = db.execute("SELECT account_no FROM accounts WHERE account_no = ?", (account_no,)).fetchone()
    if not exists:
        raise HTTPException(status_code=404, detail=f"Account {account_no} not found")

    rows = db.execute(
        """
        SELECT
            strftime('%Y-%m', txn_date) AS month,
            COUNT(*) AS txn_count,
            SUM(CASE WHEN txn_type = 'CREDIT' THEN amount ELSE 0 END) AS total_credit,
            SUM(CASE WHEN txn_type = 'DEBIT' THEN amount ELSE 0 END) AS total_debit,
            SUM(CASE WHEN txn_type = 'CREDIT' THEN amount ELSE -amount END) AS net_change
        FROM transactions
        WHERE account_no = ?
        GROUP BY strftime('%Y-%m', txn_date)
        ORDER BY month ASC
        """,
        (account_no,),
    ).fetchall()
    return [dict(r) for r in rows]