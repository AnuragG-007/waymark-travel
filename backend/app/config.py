"""Backend configuration shared by the API and PostgreSQL commands."""

import os
from pathlib import Path

from dotenv import load_dotenv
from sqlalchemy.engine import make_url
from sqlalchemy.exc import ArgumentError

PROJECT_ENV = Path(__file__).resolve().parents[2] / ".env"


def load_backend_env() -> None:
    load_dotenv(PROJECT_ENV, override=False, interpolate=False, encoding="utf-8-sig")


def setting(name: str, default: str | None = None) -> str | None:
    """Accept legacy settings on existing installations."""
    return os.getenv("WAYMARK_" + name, os.getenv("CIVICASSIST_" + name, default))


def database_url() -> str:
    value = setting("DATABASE_URL")
    if not value:
        raise RuntimeError(
            "Set WAYMARK_DATABASE_URL in the project root .env or backend environment."
        )
    try:
        url = make_url(value)
    except (ArgumentError, ValueError):
        raise RuntimeError(
            "WAYMARK_DATABASE_URL must be a valid postgresql:// connection string."
        ) from None
    if url.drivername != "postgresql" or not url.host or not url.database:
        raise RuntimeError(
            "WAYMARK_DATABASE_URL must be a postgresql:// URL with a host and database."
        )
    if url.host.lower().endswith(".neon.tech"):
        if "-pooler" in url.host.lower().split(".", 1)[0]:
            raise RuntimeError(
                "Copy the Neon connection string with Connection pooling turned off."
            )
        if url.query.get("sslmode") not in ("require", "verify-ca", "verify-full"):
            raise RuntimeError(
                "Keep the TLS settings from the Neon connection string (sslmode=require or stronger)."
            )
    if "connect_timeout" not in url.query:
        separator = "&" if "?" in value else "?"
        return f"{value}{separator}connect_timeout=10"
    return value
