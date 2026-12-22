"""Append-only audit trail."""
import json
import sqlite3

from store.db import now


def log(conn: sqlite3.Connection, actor: str, action: str, *, commit: bool = True, **details) -> None:
    """Append one audit entry. `commit=False` lets a caller put it inside its own transaction."""
    sql = "INSERT INTO audit_log (at, actor, action, details) VALUES (?, ?, ?, ?)"
    args = (now(), actor, action, json.dumps(details))
    if commit:
        with conn:
            conn.execute(sql, args)
    else:
        conn.execute(sql, args)


def history(conn: sqlite3.Connection) -> list[dict]:
    rows = conn.execute("SELECT * FROM audit_log ORDER BY id").fetchall()
    return [{**dict(r), "details": json.loads(r["details"])} for r in rows]
