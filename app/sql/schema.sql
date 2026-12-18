PRAGMA foreign_keys = ON;

-- 1. BRANCHES TABLE
CREATE TABLE IF NOT EXISTS branches (
    branch_id INTEGER PRIMARY KEY AUTOINCREMENT,
    branch_name TEXT NOT NULL UNIQUE,
    city TEXT NOT NULL,
    parent_branch_id INTEGER,
    FOREIGN KEY (parent_branch_id) REFERENCES branches(branch_id)
);

-- 2. CUSTOMERS TABLE
CREATE TABLE IF NOT EXISTS customers (
    customer_id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    email TEXT UNIQUE,
    phone TEXT NOT NULL UNIQUE CHECK(length(phone) = 10),
    city TEXT,
    dob DATE,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP
);

-- 3. ACCOUNTS TABLE
CREATE TABLE IF NOT EXISTS accounts (
    account_no INTEGER PRIMARY KEY,
    customer_id INTEGER NOT NULL,
    branch_id INTEGER NOT NULL,
    account_type TEXT CHECK(account_type IN ('SAVINGS', 'CURRENT')),
    balance REAL NOT NULL DEFAULT 0 CHECK(balance >= 0),
    status TEXT DEFAULT 'ACTIVE' CHECK(status IN ('ACTIVE', 'FROZEN', 'CLOSED')),
    opened_on DATE DEFAULT CURRENT_DATE,
    FOREIGN KEY (customer_id) REFERENCES customers(customer_id) ON DELETE RESTRICT,
    FOREIGN KEY (branch_id) REFERENCES branches(branch_id)
);

-- 4. TRANSACTIONS TABLE
CREATE TABLE IF NOT EXISTS transactions (
    txn_id INTEGER PRIMARY KEY AUTOINCREMENT,
    account_no INTEGER NOT NULL,
    txn_type TEXT CHECK(txn_type IN ('CREDIT', 'DEBIT')),
    amount REAL NOT NULL CHECK(amount > 0),
    description TEXT,
    txn_date DATETIME DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (account_no) REFERENCES accounts(account_no)
);

-- 5. AUDIT LOG TABLE (Filled ONLY by trigger)
CREATE TABLE IF NOT EXISTS audit_log (
    log_id INTEGER PRIMARY KEY AUTOINCREMENT,
    account_no INTEGER,
    old_balance REAL,
    new_balance REAL,
    changed_at DATETIME DEFAULT CURRENT_TIMESTAMP
);

-- VIEW: Joins accounts, customers, and branches
CREATE VIEW IF NOT EXISTS account_summary AS
SELECT 
    a.account_no,
    a.account_type,
    a.balance,
    a.status,
    a.opened_on,
    c.customer_id,
    c.name AS customer_name,
    c.email,
    c.phone,
    b.branch_id,
    b.branch_name,
    b.city AS branch_city
FROM accounts a
JOIN customers c ON a.customer_id = c.customer_id
JOIN branches b ON a.branch_id = b.branch_id;

-- INDEXES: Speed up statement queries and date filters
CREATE INDEX IF NOT EXISTS idx_txn_account ON transactions(account_no);
CREATE INDEX IF NOT EXISTS idx_txn_date ON transactions(txn_date);

-- TRIGGER 1: Log every balance update into audit_log automatically
CREATE TRIGGER IF NOT EXISTS trg_balance_audit
AFTER UPDATE OF balance ON accounts
FOR EACH ROW
WHEN OLD.balance != NEW.balance
BEGIN
    INSERT INTO audit_log (account_no, old_balance, new_balance)
    VALUES (NEW.account_no, OLD.balance, NEW.balance);
END;

-- TRIGGER 2: Block any transaction if the account is not ACTIVE
CREATE TRIGGER IF NOT EXISTS trg_block_inactive
BEFORE INSERT ON transactions
FOR EACH ROW
BEGIN
    SELECT RAISE(ABORT, 'Account not active')
    WHERE (SELECT status FROM accounts WHERE account_no = NEW.account_no) != 'ACTIVE';
END;

-- TRIGGER 3: Prevent deleting any transaction record
CREATE TRIGGER IF NOT EXISTS trg_no_txn_delete
BEFORE DELETE ON transactions
BEGIN
    SELECT RAISE(ABORT, 'Transactions cannot be deleted');
END;