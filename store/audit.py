"""Append-only audit trail."""
import json
import sqlite3

from store.db import now


def log(conn: sqlite3.Connection, actor: str, action: str, **details) -> None:
    with conn:
        conn.execute("INSERT INTO audit_log (at, actor, action, details) VALUES (?, ?, ?, ?)",
                     (now(), actor, action, json.dumps(details)))


def history(conn: sqlite3.Connection) -> list[dict]:
    rows = conn.execute("SELECT * FROM audit_log ORDER BY id").fetchall()
    return [{**dict(r), "details": json.loads(r["details"])} for r in rows]
