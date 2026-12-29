"""Remove expired workspaces and their private LangGraph checkpoint state."""
import argparse
from uuid import UUID

import psycopg
from langgraph.checkpoint.postgres import PostgresSaver
from psycopg.rows import dict_row

from app.config import database_url, load_backend_env


def delete_thread(db: psycopg.Connection, thread_id: UUID) -> None:
    PostgresSaver(db).delete_thread(str(thread_id))


def delete_workspace(db: psycopg.Connection, session_id: UUID) -> None:
    rows = db.execute(
        "SELECT id FROM workflow_threads WHERE session_id=%s", (session_id,)
    ).fetchall()
    saver = PostgresSaver(db)
    for row in rows:
        saver.delete_thread(str(row["id"]))
    db.execute("DELETE FROM sessions WHERE id=%s", (session_id,))


def purge_expired(dsn: str, limit: int = 100) -> int:
    if not 1 <= limit <= 1_000:
        raise ValueError("Purge batch size must be between 1 and 1000.")
    with psycopg.connect(dsn, row_factory=dict_row) as db:
        expired = db.execute(
            """SELECT id FROM sessions WHERE expires_at <= now()
               ORDER BY expires_at LIMIT %s FOR UPDATE SKIP LOCKED""",
            (limit,),
        ).fetchall()
        for row in expired:
            delete_workspace(db, row["id"])
        db.execute("DELETE FROM civic_issue_mail_daily WHERE day < current_date - 30")
    return len(expired)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--limit", type=int, default=100, help="Maximum expired sessions to remove")
    args = parser.parse_args()
    load_backend_env()
    print(f"Expired workspaces removed: {purge_expired(database_url(), args.limit)}")


if __name__ == "__main__":
    main()
