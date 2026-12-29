"""Apply numbered SQL migrations atomically and verify applied checksums."""

import hashlib
from pathlib import Path

import psycopg

from app.config import database_url, load_backend_env

MIGRATIONS = Path(__file__).resolve().parents[2] / "migrations"


def migrate(dsn: str) -> list[str]:
    applied = []
    with psycopg.connect(dsn, connect_timeout=5) as connection:
        connection.execute("SELECT pg_advisory_xact_lock(215016318)")
        connection.execute("""
            CREATE TABLE IF NOT EXISTS schema_migrations (
                migration text PRIMARY KEY,
                checksum text NOT NULL,
                applied_at timestamptz NOT NULL DEFAULT now()
            )
        """)
        paths = sorted(MIGRATIONS.glob("[0-9][0-9][0-9]_*.sql"))
        if not paths:
            raise ValueError("No SQL migrations found")
        for path in paths:
            content = path.read_text(encoding="utf-8").replace("\r\n", "\n")
            checksum = hashlib.sha256(content.encode()).hexdigest()
            stored = connection.execute(
                "SELECT checksum FROM schema_migrations WHERE migration = %s", (path.name,)
            ).fetchone()
            if stored:
                if stored[0] != checksum:
                    raise ValueError(f"Applied migration has changed: {path.name}")
                continue
            connection.execute(content)
            connection.execute(
                "INSERT INTO schema_migrations (migration, checksum) VALUES (%s, %s)",
                (path.name, checksum),
            )
            applied.append(path.name)
    return applied


if __name__ == "__main__":
    load_backend_env()
    print("New migrations:", migrate(database_url()))
