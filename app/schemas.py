from datetime import date, datetime
from enum import Enum
from typing import Literal, Optional
from pydantic import BaseModel, ConfigDict, EmailStr, Field, computed_field, field_validator, model_validator


# --- ENUMS ---
class AccountType(str, Enum):
    SAVINGS = "SAVINGS"
    CURRENT = "CURRENT"


class AccountStatus(str, Enum):
    ACTIVE = "ACTIVE"
    FROZEN = "FROZEN"
    CLOSED = "CLOSED"


class TxnType(str, Enum):
    CREDIT = "CREDIT"
    DEBIT = "DEBIT"


# --- CUSTOMER SCHEMAS ---
class CustomerCreate(BaseModel):
    name: str = Field(..., min_length=2, description="Customer full name")
    email: Optional[EmailStr] = None
    phone: str = Field(..., pattern=r"^\d{10}$", description="10-digit phone number")
    city: Optional[str] = None
    dob: Optional[date] = None

    @field_validator("name")
    @classmethod
    def clean_name(cls, v: str) -> str:
        cleaned = v.strip().title()
        if len(cleaned) < 2:
            raise ValueError("Name must be at least 2 characters after stripping spaces")
        return cleaned

    @field_validator("dob")
    @classmethod
    def check_adult(cls, v: Optional[date]) -> Optional[date]:
        if v is not None:
            today = date.today()
            age = today.year - v.year - ((today.month, today.day) < (v.month, v.day))
            if age < 18:
                raise ValueError("Customer must be at least 18 years old")
        return v


class CustomerUpdate(BaseModel):
    name: Optional[str] = Field(None, min_length=2)
    email: Optional[EmailStr] = None
    phone: Optional[str] = Field(None, pattern=r"^\d{10}$")
    city: Optional[str] = None
    dob: Optional[date] = None

    @field_validator("name")
    @classmethod
    def clean_name(cls, v: Optional[str]) -> Optional[str]:
        if v is not None:
            cleaned = v.strip().title()
            if len(cleaned) < 2:
                raise ValueError("Name must be at least 2 characters after stripping spaces")
            return cleaned
        return v

    @field_validator("dob")
    @classmethod
    def check_adult(cls, v: Optional[date]) -> Optional[date]:
        if v is not None:
            today = date.today()
            age = today.year - v.year - ((today.month, today.day) < (v.month, v.day))
            if age < 18:
                raise ValueError("Customer must be at least 18 years old")
        return v


class CustomerOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    customer_id: int
    name: str
    email: Optional[str] = None
    phone: str
    city: Optional[str] = None
    dob: Optional[date] = None
    created_at: Optional[datetime] = None


# --- ACCOUNT SCHEMAS ---
class AccountCreate(BaseModel):
    account_no: Optional[int] = Field(None, gt=0, description="Optional custom account number")
    customer_id: int = Field(..., gt=0)
    branch_id: int = Field(..., gt=0)
    account_type: AccountType
    opening_deposit: float = Field(0.0, ge=0, description="Initial deposit amount (>= 0)")


class AccountOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    account_no: int
    customer_id: int
    branch_id: int
    account_type: Literal["SAVINGS", "CURRENT"]
    balance: float
    status: Literal["ACTIVE", "FROZEN", "CLOSED"]
    opened_on: Optional[date] = None
    customer: Optional[CustomerOut] = None

    @computed_field
    @property
    def category(self) -> str:
        if self.balance >= 100_000:
            return "Premium"
        elif self.balance >= 10_000:
            return "Regular"
        return "Low"


class StatusUpdate(BaseModel):
    status: AccountStatus


# --- MONEY & TRANSACTION SCHEMAS ---
class MoneyRequest(BaseModel):
    amount: float = Field(..., gt=0, le=1_000_000, description="Amount between 0.01 and 1,000,000")
    description: str = Field(default="Cash", min_length=1)


class TransferRequest(BaseModel):
    from_account: int = Field(..., gt=0)
    to_account: int = Field(..., gt=0)
    amount: float = Field(..., gt=0, le=1_000_000)

    @model_validator(mode="after")
    def check_different_accounts(self) -> "TransferRequest":
        if self.from_account == self.to_account:
            raise ValueError("from_account and to_account must be different")
        return self


class TransactionOut(BaseModel):
    txn_id: int
    date: datetime
    type: Literal["CREDIT", "DEBIT"]
    amount: float
    description: Optional[str] = None
    running_balance: Optional[float] = None


class StatementOut(BaseModel):
    account_no: int
    customer_name: str
    branch: str
    transactions: list[TransactionOut]
    total_credit: float
    total_debit: float


class MessageOut(BaseModel):
    message: str