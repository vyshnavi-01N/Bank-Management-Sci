import pytest
from fastapi.testclient import TestClient
from app.main import app


@pytest.fixture(autouse=True)
def reset_db_before_each_test():
    """Ensures every test starts with a clean, freshly seeded database."""
    with TestClient(app) as client:
        res = client.post("/admin/reset")
        assert res.status_code == 200


def test_successful_credit_debit_and_transfer():
    with TestClient(app) as client:
        # 1. Credit 5000 to account 1001 (initial balance: 13000.0)
        credit_res = client.post("/accounts/1001/credit", json={"amount": 5000, "description": "Cash deposit"})
        assert credit_res.status_code == 200
        assert credit_res.json()["new_balance"] == 18000.0

        # 2. Debit 3000 from account 1001 -> balance becomes 15000.0
        debit_res = client.post("/accounts/1001/debit", json={"amount": 3000, "description": "ATM withdrawal"})
        assert debit_res.status_code == 200
        assert debit_res.json()["new_balance"] == 15000.0

        # 3. Transfer 2000 from 1001 (15000.0) to 1003 (initial balance: 9500.0)
        transfer_res = client.post("/transfers", json={"from_account": 1001, "to_account": 1003, "amount": 2000})
        assert transfer_res.status_code == 200
        data = transfer_res.json()
        assert data["from_account"]["balance"] == 13000.0
        assert data["to_account"]["balance"] == 11500.0

        # Verify statement shows recorded transactions
        stmt_res = client.get("/accounts/1001/statement")
        assert stmt_res.status_code == 200
        descriptions = [t["description"] for t in stmt_res.json()["transactions"]]
        assert "Transfer to 1003" in descriptions


def test_debit_more_than_balance_returns_400():
    with TestClient(app) as client:
        # Account 1002 has balance 12000.0
        res = client.post("/accounts/1002/debit", json={"amount": 50000, "description": "Too big"})
        assert res.status_code == 400
        assert "Insufficient balance" in res.json()["detail"]


def test_transfer_failing_partway_rolls_back_both_balances():
    with TestClient(app) as client:
        # Account 1001 is ACTIVE (13000.0), Account 1007 is FROZEN (8000.0)
        # Sender debit happens first, then receiver credit fails -> must ROLLBACK both!
        res = client.post("/transfers", json={"from_account": 1001, "to_account": 1007, "amount": 2000})
        assert res.status_code == 403

        bal_1001 = client.get("/accounts/1001/balance").json()["balance"]
        bal_1007 = client.get("/accounts/1007/balance").json()["balance"]
        assert bal_1001 == 13000.0
        assert bal_1007 == 8000.0


def test_duplicate_phone_returns_409():
    with TestClient(app) as client:
        # Phone '9876543210' already belongs to Riya Sharma in seed.sql
        res = client.post(
            "/customers",
            json={
                "name": "Duplicate User",
                "email": "unique.email@example.com",
                "phone": "9876543210",
                "city": "Pune",
                "dob": "1995-01-01",
            },
        )
        assert res.status_code == 409


def test_negative_amount_and_invalid_phone_return_422():
    with TestClient(app) as client:
        # Negative deposit amount
        neg_res = client.post("/accounts/1001/credit", json={"amount": -500, "description": "Invalid"})
        assert neg_res.status_code == 422

        # Invalid phone (not 10 digits)
        phone_res = client.post(
            "/customers",
            json={
                "name": "Bad Phone",
                "phone": "12345",
                "dob": "1995-01-01",
            },
        )
        assert phone_res.status_code == 422

        # Transfer to same account
        same_acc_res = client.post("/transfers", json={"from_account": 1001, "to_account": 1001, "amount": 500})
        assert same_acc_res.status_code == 422


def test_credit_to_frozen_account_returns_403_and_blocks_insert():
    with TestClient(app) as client:
        # Account 1007 is FROZEN in seed.sql with 0 transactions
        res = client.post("/accounts/1007/credit", json={"amount": 1000, "description": "Blocked deposit"})
        assert res.status_code == 403

        # Confirm balance stayed 8000.0 and no transaction was inserted
        bal = client.get("/accounts/1007/balance").json()["balance"]
        assert bal == 8000.0
        stmt = client.get("/accounts/1007/statement").json()
        assert len(stmt["transactions"]) == 0


def test_delete_customer_with_accounts_returns_409():
    with TestClient(app) as client:
        # Customer 1 (Riya Sharma) owns accounts 1001 and 1002
        res = client.delete("/customers/1")
        assert res.status_code == 409


def test_balance_change_creates_audit_log_row():
    with TestClient(app) as client:
        before_logs = client.get("/reports/audit/1001").json()
        assert len(before_logs) == 0

        # Perform a deposit of 2500.0 (13000.0 -> 15500.0)
        res = client.post("/accounts/1001/credit", json={"amount": 2500, "description": "Audit test"})
        assert res.status_code == 200

        after_logs = client.get("/reports/audit/1001").json()
        assert len(after_logs) == 1
        assert after_logs[0]["old_balance"] == 13000.0
        assert after_logs[0]["new_balance"] == 15500.0