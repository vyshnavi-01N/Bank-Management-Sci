import calendar
import sqlite3
from fastapi import APIRouter, Depends, HTTPException, Path, Query
from app.database import get_db

router = APIRouter(prefix="/reports", tags=["Reports"])


@router.get("/bank-summary", summary="Overall bank balance statistics")
def bank_summary(db: sqlite3.Connection = Depends(get_db)):
    row = db.execute(
        """
        SELECT
            COUNT(*) AS total_accounts,
            ROUND(COALESCE(SUM(balance), 0), 2) AS total_balance,
            ROUND(COALESCE(AVG(balance), 0), 2) AS average_balance,
            ROUND(COALESCE(MAX(balance), 0), 2) AS highest_balance,
            ROUND(COALESCE(MIN(balance), 0), 2) AS lowest_balance
        FROM accounts
        """
    ).fetchone()
    return dict(row)


@router.get("/branch-totals", summary="Total accounts and money per branch")
def branch_totals(db: sqlite3.Connection = Depends(get_db)):
    rows = db.execute(
        """
        SELECT
            b.branch_id,
            b.branch_name,
            b.city,
            COUNT(a.account_no) AS account_count,
            ROUND(COALESCE(SUM(a.balance), 0), 2) AS total_balance
        FROM branches b
        LEFT JOIN accounts a ON b.branch_id = a.branch_id
        GROUP BY b.branch_id, b.branch_name, b.city
        ORDER BY total_balance DESC
        """
    ).fetchall()
    return [dict(r) for r in rows]


@router.get("/rich-branches", summary="Branches with total deposits above a threshold")
def rich_branches(
    min_total: float = Query(100000, ge=0, description="Minimum total branch balance"),
    db: sqlite3.Connection = Depends(get_db),
):
    rows = db.execute(
        """
        SELECT
            b.branch_id,
            b.branch_name,
            b.city,
            COUNT(a.account_no) AS account_count,
            ROUND(SUM(a.balance), 2) AS total_balance
        FROM branches b
        JOIN accounts a ON b.branch_id = a.branch_id
        GROUP BY b.branch_id, b.branch_name, b.city
        HAVING SUM(a.balance) >= ?
        ORDER BY total_balance DESC
        """,
        (min_total,),
    ).fetchall()
    return [dict(r) for r in rows]


@router.get("/cities", summary="Distinct cities where customers live")
def customer_cities(db: sqlite3.Connection = Depends(get_db)):
    rows = db.execute(
        """
        SELECT DISTINCT city
        FROM customers
        WHERE city IS NOT NULL
        ORDER BY city ASC
        """
    ).fetchall()
    return {"cities": [r["city"] for r in rows]}


@router.get("/customer-category", summary="Categorize accounts into Premium, Regular, or Low")
def customer_category(db: sqlite3.Connection = Depends(get_db)):
    rows = db.execute(
        """
        SELECT
            a.account_no,
            c.name AS customer_name,
            a.balance,
            CASE
                WHEN a.balance >= 100000 THEN 'Premium'
                WHEN a.balance >= 10000 THEN 'Regular'
                ELSE 'Low'
            END AS category
        FROM accounts a
        JOIN customers c ON a.customer_id = c.customer_id
        ORDER BY a.balance DESC
        """
    ).fetchall()
    return [dict(r) for r in rows]


@router.get("/big-spenders", summary="Customers with a single transaction >= amount")
def big_spenders(
    amount: float = Query(50000, gt=0),
    db: sqlite3.Connection = Depends(get_db),
):
    rows = db.execute(
        """
        SELECT customer_id, name, email, phone, city
        FROM customers
        WHERE customer_id IN (
            SELECT DISTINCT a.customer_id
            FROM accounts a
            JOIN transactions t ON a.account_no = t.account_no
            WHERE t.amount >= ?
        )
        ORDER BY customer_id ASC
        """,
        (amount,),
    ).fetchall()
    return [dict(r) for r in rows]


@router.get("/frozen-customers", summary="Customers who own at least one FROZEN account")
def frozen_customers(db: sqlite3.Connection = Depends(get_db)):
    rows = db.execute(
        """
        SELECT c.customer_id, c.name, c.email, c.phone, c.city
        FROM customers c
        WHERE EXISTS (
            SELECT 1
            FROM accounts a
            WHERE a.customer_id = c.customer_id
              AND a.status = 'FROZEN'
        )
        """
    ).fetchall()
    return [dict(r) for r in rows]


@router.get("/largest-txn", summary="Largest transaction per account using a correlated subquery")
def largest_transaction_per_account(db: sqlite3.Connection = Depends(get_db)):
    rows = db.execute(
        """
        SELECT
            t.account_no,
            t.txn_id,
            t.txn_type,
            t.amount AS max_amount,
            t.description,
            t.txn_date
        FROM transactions t
        WHERE t.txn_id = (
            SELECT t2.txn_id
            FROM transactions t2
            WHERE t2.account_no = t.account_no
            ORDER BY t2.amount DESC, t2.txn_id ASC
            LIMIT 1
        )
        ORDER BY t.account_no ASC
        """
    ).fetchall()
    return [dict(r) for r in rows]


@router.get("/credit-debit-sets", summary="Demonstrate UNION, UNION ALL, INTERSECT, and EXCEPT")
def credit_debit_sets(db: sqlite3.Connection = Depends(get_db)):
    either_union = db.execute(
        """
        SELECT account_no FROM transactions WHERE txn_type = 'CREDIT'
        UNION
        SELECT account_no FROM transactions WHERE txn_type = 'DEBIT'
        ORDER BY account_no
        """
    ).fetchall()

    all_occurrences = db.execute(
        """
        SELECT COUNT(*) AS total_legs FROM (
            SELECT account_no FROM transactions WHERE txn_type = 'CREDIT'
            UNION ALL
            SELECT account_no FROM transactions WHERE txn_type = 'DEBIT'
        )
        """
    ).fetchone()

    both_intersect = db.execute(
        """
        SELECT account_no FROM transactions WHERE txn_type = 'CREDIT'
        INTERSECT
        SELECT account_no FROM transactions WHERE txn_type = 'DEBIT'
        ORDER BY account_no
        """
    ).fetchall()

    credits_only_except = db.execute(
        """
        SELECT account_no FROM transactions WHERE txn_type = 'CREDIT'
        EXCEPT
        SELECT account_no FROM transactions WHERE txn_type = 'DEBIT'
        ORDER BY account_no
        """
    ).fetchall()

    return {
        "accounts_with_either_credit_or_debit_UNION": [r["account_no"] for r in either_union],
        "total_credit_and_debit_rows_UNION_ALL": all_occurrences["total_legs"],
        "accounts_with_both_credit_and_debit_INTERSECT": [r["account_no"] for r in both_intersect],
        "accounts_with_credits_only_EXCEPT": [r["account_no"] for r in credits_only_except],
    }


@router.get("/branch-ranking", summary="Rank accounts by balance within each branch")
def branch_ranking(db: sqlite3.Connection = Depends(get_db)):
    rows = db.execute(
        """
        SELECT
            b.branch_name,
            a.account_no,
            c.name AS customer_name,
            a.balance,
            RANK() OVER (PARTITION BY b.branch_id ORDER BY a.balance DESC) AS balance_rank,
            DENSE_RANK() OVER (PARTITION BY b.branch_id ORDER BY a.balance DESC) AS dense_balance_rank
        FROM accounts a
        JOIN branches b ON a.branch_id = b.branch_id
        JOIN customers c ON a.customer_id = c.customer_id
        ORDER BY b.branch_name ASC, balance_rank ASC
        """
    ).fetchall()
    return [dict(r) for r in rows]


@router.get("/txn-changes/{account_no}", summary="Compare each transaction to the previous one using LAG()")
def transaction_changes(account_no: int, db: sqlite3.Connection = Depends(get_db)):
    exists = db.execute("SELECT account_no FROM accounts WHERE account_no = ?", (account_no,)).fetchone()
    if not exists:
        raise HTTPException(status_code=404, detail=f"Account {account_no} not found")

    rows = db.execute(
        """
        SELECT
            ROW_NUMBER() OVER (ORDER BY txn_date ASC, txn_id ASC) AS seq_no,
            txn_id,
            txn_date,
            txn_type,
            amount,
            LAG(amount) OVER (ORDER BY txn_date ASC, txn_id ASC) AS prev_amount,
            ROUND(amount - COALESCE(LAG(amount) OVER (ORDER BY txn_date ASC, txn_id ASC), 0), 2) AS diff_from_prev
        FROM transactions
        WHERE account_no = ?
        ORDER BY txn_date ASC, txn_id ASC
        """,
        (account_no,),
    ).fetchall()
    return [dict(r) for r in rows]


@router.get("/daily/{year}/{month}", summary="Daily totals for a month including zero-activity days (Recursive CTE)")
def daily_activity_report(
    year: int = Path(..., ge=2000, le=2100),
    month: int = Path(..., ge=1, le=12),
    db: sqlite3.Connection = Depends(get_db),
):
    last_day = calendar.monthrange(year, month)[1]
    start_date = f"{year:04d}-{month:02d}-01"
    end_date = f"{year:04d}-{month:02d}-{last_day:02d}"

    rows = db.execute(
        """
        WITH RECURSIVE all_days(day_str) AS (
            SELECT ?
            UNION ALL
            SELECT date(day_str, '+1 day')
            FROM all_days
            WHERE day_str < ?
        )
        SELECT
            d.day_str AS date,
            COUNT(t.txn_id) AS txn_count,
            ROUND(COALESCE(SUM(CASE WHEN t.txn_type = 'CREDIT' THEN t.amount ELSE 0 END), 0), 2) AS total_credit,
            ROUND(COALESCE(SUM(CASE WHEN t.txn_type = 'DEBIT' THEN t.amount ELSE 0 END), 0), 2) AS total_debit
        FROM all_days d
        LEFT JOIN transactions t ON date(t.txn_date) = d.day_str
        GROUP BY d.day_str
        ORDER BY d.day_str ASC
        """,
        (start_date, end_date),
    ).fetchall()
    return [dict(r) for r in rows]


@router.get("/branch-hierarchy", summary="Branch and parent branch using a SELF JOIN")
def branch_hierarchy(db: sqlite3.Connection = Depends(get_db)):
    rows = db.execute(
        """
        SELECT
            child.branch_id,
            child.branch_name,
            child.city,
            COALESCE(parent.branch_name, 'Head Office (No Parent)') AS parent_branch
        FROM branches child
        LEFT JOIN branches parent ON child.parent_branch_id = parent.branch_id
        ORDER BY child.branch_id ASC
        """
    ).fetchall()
    return [dict(r) for r in rows]


@router.get("/account-offers", summary="Every customer paired with every account type (CROSS JOIN)")
def account_offers(db: sqlite3.Connection = Depends(get_db)):
    rows = db.execute(
        """
        WITH account_types(offer_type) AS (
            VALUES ('SAVINGS'), ('CURRENT')
        )
        SELECT
            c.customer_id,
            c.name AS customer_name,
            c.city,
            at.offer_type AS eligible_account_type
        FROM customers c
        CROSS JOIN account_types at
        ORDER BY c.customer_id ASC, at.offer_type ASC
        """
    ).fetchall()
    return [dict(r) for r in rows]


@router.get("/summary-view", summary="Read data directly from the account_summary SQL View")
def summary_view(db: sqlite3.Connection = Depends(get_db)):
    rows = db.execute("SELECT * FROM account_summary ORDER BY account_no ASC").fetchall()
    return [dict(r) for r in rows]


@router.get("/customer-ages", summary="Calculate customer ages from DOB using julianday()")
def customer_ages(db: sqlite3.Connection = Depends(get_db)):
    rows = db.execute(
        """
        SELECT
            customer_id,
            name,
            dob,
            CAST((julianday(date('now')) - julianday(dob)) / 365.25 AS INTEGER) AS age_years
        FROM customers
        WHERE dob IS NOT NULL
        ORDER BY age_years DESC
        """
    ).fetchall()
    return [dict(r) for r in rows]


@router.get("/audit/{account_no}", summary="View balance change history recorded by database trigger")
def audit_history(account_no: int, db: sqlite3.Connection = Depends(get_db)):
    exists = db.execute("SELECT account_no FROM accounts WHERE account_no = ?", (account_no,)).fetchone()
    if not exists:
        raise HTTPException(status_code=404, detail=f"Account {account_no} not found")

    rows = db.execute(
        """
        SELECT log_id, account_no, old_balance, new_balance, changed_at
        FROM audit_log
        WHERE account_no = ?
        ORDER BY log_id ASC
        """,
        (account_no,),
    ).fetchall()
    return [dict(r) for r in rows]