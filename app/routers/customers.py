import sqlite3
from typing import Literal, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from app.database import get_db
from app.schemas import CustomerCreate, CustomerOut, CustomerUpdate, MessageOut

router = APIRouter(prefix="/customers", tags=["Customers"])


@router.post("", response_model=CustomerOut, status_code=status.HTTP_201_CREATED, summary="Add a new customer")
def create_customer(customer: CustomerCreate, db: sqlite3.Connection = Depends(get_db)):
    cursor = db.execute(
        """
        INSERT INTO customers (name, email, phone, city, dob)
        VALUES (?, ?, ?, ?, ?)
        """,
        (
            customer.name,
            customer.email,
            customer.phone,
            customer.city,
            customer.dob.isoformat() if customer.dob else None,
        ),
    )
    db.commit()
    new_id = cursor.lastrowid
    row = db.execute("SELECT * FROM customers WHERE customer_id = ?", (new_id,)).fetchone()
    return dict(row)


@router.post("/bulk", response_model=MessageOut, status_code=status.HTTP_201_CREATED, summary="Bulk insert customers")
def bulk_create_customers(customers: list[CustomerCreate], db: sqlite3.Connection = Depends(get_db)):
    records = [
        (
            c.name,
            c.email,
            c.phone,
            c.city,
            c.dob.isoformat() if c.dob else None,
        )
        for c in customers
    ]
    cursor = db.executemany(
        """
        INSERT OR IGNORE INTO customers (name, email, phone, city, dob)
        VALUES (?, ?, ?, ?, ?)
        """,
        records,
    )
    db.commit()
    return {"message": f"Bulk operation completed. {cursor.rowcount} new customer(s) added."}


@router.put("/upsert", response_model=CustomerOut, summary="Insert or update customer by phone")
def upsert_customer(customer: CustomerCreate, db: sqlite3.Connection = Depends(get_db)):
    db.execute(
        """
        INSERT INTO customers (name, email, phone, city, dob)
        VALUES (?, ?, ?, ?, ?)
        ON CONFLICT(phone) DO UPDATE SET
            name = excluded.name,
            email = excluded.email,
            city = excluded.city,
            dob = excluded.dob
        """,
        (
            customer.name,
            customer.email,
            customer.phone,
            customer.city,
            customer.dob.isoformat() if customer.dob else None,
        ),
    )
    db.commit()
    row = db.execute("SELECT * FROM customers WHERE phone = ?", (customer.phone,)).fetchone()
    return dict(row)


@router.get("", response_model=list[CustomerOut], summary="List customers with filters and pagination")
def list_customers(
    name: Optional[str] = Query(None, description="Partial name search"),
    city: Optional[list[str]] = Query(None, description="Repeatable city filter, e.g. ?city=Pune&city=Delhi"),
    sort_by: Literal["customer_id", "name", "city", "created_at"] = Query("customer_id"),
    page: int = Query(1, ge=1),
    page_size: int = Query(10, ge=1, le=100),
    db: sqlite3.Connection = Depends(get_db),
):
    conditions = []
    params = []

    if name:
        conditions.append("name LIKE ?")
        params.append(f"%{name}%")

    if city:
        placeholders = ", ".join(["?"] * len(city))
        conditions.append(f"city IN ({placeholders})")
        params.extend(city)

    where_clause = f"WHERE {' AND '.join(conditions)}" if conditions else ""
    offset = (page - 1) * page_size

    # sort_by is validated via Literal enum, so interpolating column name is safe
    query = f"""
        SELECT * FROM customers
        {where_clause}
        ORDER BY {sort_by} ASC
        LIMIT ? OFFSET ?
    """
    params.extend([page_size, offset])

    rows = db.execute(query, params).fetchall()
    return [dict(r) for r in rows]


@router.get("/without-accounts", response_model=list[CustomerOut], summary="Customers with no bank accounts")
def customers_without_accounts(db: sqlite3.Connection = Depends(get_db)):
    rows = db.execute(
        """
        SELECT c.*
        FROM customers c
        LEFT JOIN accounts a ON c.customer_id = a.customer_id
        WHERE a.account_no IS NULL
        """
    ).fetchall()
    return [dict(r) for r in rows]


@router.get("/missing-email", summary="Customers with missing email using COALESCE")
def customers_missing_email(db: sqlite3.Connection = Depends(get_db)):
    rows = db.execute(
        """
        SELECT
            customer_id,
            name,
            COALESCE(email, 'No Email Provided') AS email_display,
            phone,
            city
        FROM customers
        WHERE email IS NULL
        """
    ).fetchall()
    return [dict(r) for r in rows]


@router.get("/{customer_id}", response_model=CustomerOut, summary="Get a single customer by ID")
def get_customer(customer_id: int, db: sqlite3.Connection = Depends(get_db)):
    row = db.execute("SELECT * FROM customers WHERE customer_id = ?", (customer_id,)).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail=f"Customer {customer_id} not found")
    return dict(row)


@router.patch("/{customer_id}", response_model=CustomerOut, summary="Partially update a customer")
def update_customer(customer_id: int, updates: CustomerUpdate, db: sqlite3.Connection = Depends(get_db)):
    existing = db.execute("SELECT * FROM customers WHERE customer_id = ?", (customer_id,)).fetchone()
    if not existing:
        raise HTTPException(status_code=404, detail=f"Customer {customer_id} not found")

    update_data = updates.model_dump(exclude_unset=True)
    if not update_data:
        raise HTTPException(status_code=400, detail="No fields provided for update")

    if "dob" in update_data and update_data["dob"] is not None:
        update_data["dob"] = update_data["dob"].isoformat()

    set_clause = ", ".join([f"{col} = ?" for col in update_data.keys()])
    values = list(update_data.values()) + [customer_id]

    db.execute(f"UPDATE customers SET {set_clause} WHERE customer_id = ?", values)
    db.commit()

    row = db.execute("SELECT * FROM customers WHERE customer_id = ?", (customer_id,)).fetchone()
    return dict(row)


@router.delete("/{customer_id}", response_model=MessageOut, summary="Delete a customer")
def delete_customer(customer_id: int, db: sqlite3.Connection = Depends(get_db)):
    existing = db.execute("SELECT * FROM customers WHERE customer_id = ?", (customer_id,)).fetchone()
    if not existing:
        raise HTTPException(status_code=404, detail=f"Customer {customer_id} not found")

    # If customer still has accounts, ON DELETE RESTRICT raises sqlite3.IntegrityError -> 409 Conflict
    db.execute("DELETE FROM customers WHERE customer_id = ?", (customer_id,))
    db.commit()
    return {"message": f"Customer {customer_id} deleted successfully"}