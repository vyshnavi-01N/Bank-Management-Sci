import sqlite3
from contextlib import asynccontextmanager
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from app.database import init_db
from app.routers import accounts, admin, customers, reports, transfers


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    yield


app = FastAPI(
    title="Bank Account Management API",
    description="REST API for managing bank customers, accounts, transactions, and reports using FastAPI & raw SQLite.",
    version="1.0.0",
    lifespan=lifespan,
)

# Allow React frontend (Vite dev server) to communicate with FastAPI
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(sqlite3.IntegrityError)
async def sqlite_integrity_error_handler(request: Request, exc: sqlite3.IntegrityError):
    error_msg = str(exc)
    if "FOREIGN KEY constraint failed" in error_msg:
        detail = "Operation blocked: record is referenced by other records or invalid foreign key."
    elif "UNIQUE constraint failed" in error_msg:
        detail = f"Duplicate record conflict: {error_msg}"
    else:
        detail = f"Database integrity error: {error_msg}"

    return JSONResponse(status_code=409, content={"detail": detail})


app.include_router(customers.router)
app.include_router(accounts.router)
app.include_router(transfers.router)
app.include_router(reports.router)
app.include_router(admin.router)


@app.get("/", tags=["Health"])
def root():
    return {"message": "Bank Account Management API is running! Visit /docs for Swagger UI."}