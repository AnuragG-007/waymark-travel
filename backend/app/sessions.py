"""Shared session ownership, intake limits and database health checks."""

import hashlib
import logging
import secrets
from uuid import uuid4

import psycopg
from fastapi import Request, Response
from fastapi.responses import JSONResponse
from psycopg.rows import dict_row

from app.config import database_url as dsn
from app.config import setting
from app.errors import ServiceError

logger = logging.getLogger("uvicorn.error")


def failure(code, status, fields=None):
    error = {"code": code, "trace_id": str(uuid4())}
    if status >= 500:
        logger.warning(
            "waymark_error status=%s code=%s trace_id=%s",
            status,
            code,
            error["trace_id"],
        )
    if fields:
        error["fields"] = fields
    return JSONResponse({"error": error}, status_code=status)


def owned(request: Request):
    token = request.cookies.get("waymark_session") or request.cookies.get(
        "civic_session", ""
    )
    with (
        psycopg.connect(dsn(), row_factory=dict_row, autocommit=True) as db,
        db.transaction(),
    ):
        db.execute("SET LOCAL lock_timeout = '5s'")
        row = db.execute(
            "SELECT id FROM sessions WHERE token_hash=%s AND expires_at>now() FOR NO KEY UPDATE",
            (hashlib.sha256(token.encode()).digest(),),
        ).fetchone()
        if not row:
            raise ServiceError("session_required", 401)
        yield db, row["id"]


def new_session(response: Response, request: Request):
    token = secrets.token_urlsafe(32)
    with psycopg.connect(dsn()) as db:
        booked = db.execute("""
            INSERT INTO civic_session_intake (singleton, minute, count)
            VALUES (true, date_trunc('minute', now()), 1)
            ON CONFLICT (singleton) DO UPDATE SET
                minute=EXCLUDED.minute,
                count=CASE WHEN civic_session_intake.minute=EXCLUDED.minute
                    THEN civic_session_intake.count+1 ELSE 1 END
            WHERE civic_session_intake.minute < EXCLUDED.minute OR civic_session_intake.count < 60
            RETURNING count
        """).fetchone()
        if not booked:
            throttled = failure("session_rate_limit", 429)
            throttled.headers["Retry-After"] = "60"
            return throttled
        db.execute(
            "INSERT INTO sessions(token_hash,expires_at) VALUES (%s,now()+interval '7 days')",
            (hashlib.sha256(token.encode()).digest(),),
        )
    response.set_cookie(
        "waymark_session"
        if request.headers.get("x-waymark") == "1"
        else "civic_session",
        token,
        max_age=604800,
        httponly=True,
        samesite="strict",
        secure=setting("SECURE_COOKIE") == "1",
        path="/",
    )
    return {"created": True}


def health():
    with psycopg.connect(dsn(), connect_timeout=3) as db:
        db.execute("SELECT 1")
    return {"status": "ok"}
