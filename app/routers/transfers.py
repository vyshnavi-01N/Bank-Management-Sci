import sqlite3
from fastapi import APIRouter, Depends, HTTPException
from app.database import get_db
from app.schemas import TransferRequest

router = APIRouter(prefix="/transfers", tags=["Transfers"])


def _execute_single_transfer(db: sqlite3.Connection, req: TransferRequest) -> dict:
    """Validates and executes one transfer inside an active transaction or savepoint."""
    sender = db.execute(
        "SELECT account_no, balance, status FROM accounts WHERE account_no = ?",
        (req.from_account,),
    ).fetchone()
    if not sender:
        raise HTTPException(status_code=404, detail=f"Source account {req.from_account} not found")

    receiver = db.execute(
        "SELECT account_no, balance, status FROM accounts WHERE account_no = ?",
        (req.to_account,),
    ).fetchone()
    if not receiver:
        raise HTTPException(status_code=404, detail=f"Destination account {req.to_account} not found")

    if sender["status"] != "ACTIVE":
        raise HTTPException(
            status_code=403,
            detail=f"Source account {req.from_account} is {sender['status']} and cannot send funds",
        )

    if receiver["status"] != "ACTIVE":
        raise HTTPException(
            status_code=403,
            detail=f"Destination account {req.to_account} is {receiver['status']} and cannot receive funds",
        )

    if sender["balance"] < req.amount:
        raise HTTPException(
            status_code=400,
            detail=f"Insufficient balance in account {req.from_account}. Available: {sender['balance']}",
        )

    # 1. Debit sender
    db.execute(
        "UPDATE accounts SET balance = balance - ? WHERE account_no = ?",
        (req.amount, req.from_account),
    )
    # 2. Credit receiver
    db.execute(
        "UPDATE accounts SET balance = balance + ? WHERE account_no = ?",
        (req.amount, req.to_account),
    )
    # 3. Record DEBIT transaction
    db.execute(
        """
        INSERT INTO transactions (account_no, txn_type, amount, description)
        VALUES (?, 'DEBIT', ?, ?)
        """,
        (req.from_account, req.amount, f"Transfer to {req.to_account}"),
    )
    # 4. Record CREDIT transaction
    db.execute(
        """
        INSERT INTO transactions (account_no, txn_type, amount, description)
        VALUES (?, 'CREDIT', ?, ?)
        """,
        (req.to_account, req.amount, f"Transfer from {req.from_account}"),
    )

    new_from_bal = db.execute(
        "SELECT balance FROM accounts WHERE account_no = ?", (req.from_account,)
    ).fetchone()["balance"]
    new_to_bal = db.execute(
        "SELECT balance FROM accounts WHERE account_no = ?", (req.to_account,)
    ).fetchone()["balance"]

    return {
        "from_account": {"account_no": req.from_account, "balance": new_from_bal},
        "to_account": {"account_no": req.to_account, "balance": new_to_bal},
    }


@router.post("", summary="Transfer money between two accounts atomically")
def transfer_money(req: TransferRequest, db: sqlite3.Connection = Depends(get_db)):
    try:
        db.execute("BEGIN")
        balances = _execute_single_transfer(db, req)
        db.commit()
    except HTTPException:
        db.rollback()
        raise
    except sqlite3.DatabaseError as e:
        db.rollback()
        if "Account not active" in str(e):
            raise HTTPException(status_code=403, detail="Account not active")
        raise HTTPException(status_code=400, detail=str(e))

    return {
        "message": "Transfer successful",
        "from_account": balances["from_account"],
        "to_account": balances["to_account"],
    }


@router.post("/bulk", summary="Process multiple transfers using SAVEPOINTs (skip failed ones)")
def bulk_transfer_money(transfers: list[TransferRequest], db: sqlite3.Connection = Depends(get_db)):
    succeeded = []
    failed = []

    db.execute("BEGIN")
    try:
        for idx, req in enumerate(transfers):
            sp_name = f"sp_transfer_{idx}"
            db.execute(f"SAVEPOINT {sp_name}")
            try:
                balances = _execute_single_transfer(db, req)
                db.execute(f"RELEASE SAVEPOINT {sp_name}")
                succeeded.append(
                    {
                        "index": idx,
                        "from_account": req.from_account,
                        "to_account": req.to_account,
                        "amount": req.amount,
                        "updated_balances": balances,
                    }
                )
            except (HTTPException, sqlite3.DatabaseError) as exc:
                db.execute(f"ROLLBACK TO SAVEPOINT {sp_name}")
                db.execute(f"RELEASE SAVEPOINT {sp_name}")
                reason = exc.detail if isinstance(exc, HTTPException) else str(exc)
                failed.append(
                    {
                        "index": idx,
                        "from_account": req.from_account,
                        "to_account": req.to_account,
                        "amount": req.amount,
                        "error": reason,
                    }
                )
        db.commit()
    except Exception:
        db.rollback()
        raise

    return {
        "message": f"Bulk transfer finished: {len(succeeded)} succeeded, {len(failed)} failed.",
        "succeeded": succeeded,
        "failed": failed,
    }