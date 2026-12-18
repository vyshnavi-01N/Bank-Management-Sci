# Bank Account Management System (Full-Stack)

A full-stack banking management application built with a **FastAPI + raw SQLite** backend (no ORM) and a **ReactJS + Vite** frontend portal.

## Screenshots

### Login Screen (Staff & Customer)
![Login Screen](screenshots/login.png)

### Bank Overview & Branch Summary
![Bank Overview](screenshots/dashboard.png)

### Accounts, Deposits & Withdrawals
![Accounts and Deposit](screenshots/accounts.png)

### Atomic Money Transfers
![Money Transfers](screenshots/transfers.png)

### Account Statement & Trigger Audit Log
![Statements and Audit Log](screenshots/statements.png)

---

## Tech Stack

- **Backend:** FastAPI, Pydantic v2, Raw SQLite (`sqlite3`, no ORM), Uvicorn
- **Frontend:** ReactJS (18.x), Vite (5.x), CSS
- **Testing:** `pytest`, FastAPI `TestClient`, `httpx`

---

## Project Structure

```text
bank_api/
├── requirements.txt        # Python dependencies
├── README.md               # Project documentation
├── screenshots/            # Frontend UI screenshots
├── app/
│   ├── main.py             # FastAPI app, CORS, lifespan startup, global error handler
│   ├── database.py         # SQLite connection manager, PRAGMA foreign_keys, init_db()
│   ├── schemas.py          # Pydantic v2 request/response validation & computed fields
│   ├── routers/
│   │   ├── customers.py    # 9 endpoints: CRUD, bulk insert, upsert, search, pagination
│   │   ├── accounts.py     # 10 endpoints: open, balance, status, credit, debit, statements
│   │   ├── transfers.py    # 2 endpoints: atomic single transfer & bulk SAVEPOINT transfers
│   │   ├── reports.py      # 17 endpoints: analytics, window functions, CTEs, set ops, audit log
│   │   └── admin.py        # 5 endpoints: schema alter, indexes, query plan, DB reset
│   └── sql/
│       ├── schema.sql      # 5 tables, 1 view, 2 indexes, 3 triggers
│       └── seed.sql        # Sample data (5 branches, 11 customers, 16 accounts, 52 txns)
├── tests/
│   └── test_api.py         # 8 automated pytest cases
└── frontend/
    ├── package.json
    └── src/
        ├── App.jsx         # Dual-role login, dashboard, customers, accounts, transfers, statements
        └── App.css         # Responsive banking UI styles
```

---

## Key Features

### Database & SQL Concepts
- **5 Tables:** `branches`, `customers`, `accounts`, `transactions`, `audit_log`
- **Constraints:** `UNIQUE` phone numbers, `CHECK` constraints (10-digit phone, non-negative balance), `FOREIGN KEY ... ON DELETE RESTRICT`
- **3 Automatic Triggers:**
  - `trg_balance_audit` — automatically logs `old_balance` and `new_balance` to `audit_log` on every account balance `UPDATE`
  - `trg_block_inactive` — blocks transactions on `FROZEN` / `CLOSED` accounts
  - Prevents deletion of historical transaction records
- **Advanced SQL Queries:** Parameterized queries (`?` placeholders) preventing SQL injection, `SUM() OVER` running balances, `RANK()`, `DENSE_RANK()`, `LAG()`, `WITH RECURSIVE` CTEs, `UNION` / `INTERSECT` / `EXCEPT`, correlated subqueries, views (`account_summary`), and `SAVEPOINT` batch transfers.

### Backend API & Validation
- **Atomic Transactions:** `POST /transfers` executes inside `BEGIN ... COMMIT` with automatic `ROLLBACK` on any failure.
- **Pydantic v2 Validation:** Enforces 10-digit phone numbers, title-cased names, age >= 18, positive amounts, and `from_account != to_account`.
- **Global Error Handling:** Clean HTTP status codes (`200`, `201`, `400`, `403`, `409`, `422`).
- **CORS Enabled:** Configured in `app/main.py` for `http://localhost:5173`.

### Frontend ReactJS Portal
- **Dual-Role Login:**
  - **Bank Staff:** `staff@bank.com` / `bank123` (full access to overview, customer registration/deletion, account opening, freeze/activate controls, transfers, statements, and audit logs)
  - **Customer:** Log in with any registered 10-digit phone number (e.g., `9876543210` for Riya Sharma)

---

## How to Run Locally

### 1. Start the FastAPI Backend (Terminal 1)
```bash
cd bank_api
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload
```
- **API & Swagger UI:** `http://127.0.0.1:8000/docs`

### 2. Start the ReactJS Frontend (Terminal 2)
```bash
cd bank_api/frontend
npm install
npm run dev
```
- **React Banking Portal:** `http://localhost:5173`

### 3. Run Automated Tests
```bash
python3 -m pytest -v
```
Covers all 8 test cases:
1. Valid credit, debit, and transfer (`200`)
2. Debit exceeding balance (`400`)
3. Mid-transfer failure rollback (`403` + `ROLLBACK`)
4. Duplicate phone number (`409`)
5. Negative amount & invalid phone (`422`)
6. Credit to frozen account blocked by API & trigger (`403`)
7. Deleting customer with existing accounts (`409`)
8. Automatic `audit_log` creation via SQLite trigger