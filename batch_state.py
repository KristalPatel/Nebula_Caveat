"""The batch table: which files are QUEUED, DONE or FAILED. Lives in the same database file as the records."""
import sqlite3
from datetime import datetime, timezone

TABLE = """CREATE TABLE IF NOT EXISTS batch_files (
    path TEXT PRIMARY KEY, sha TEXT, status TEXT NOT NULL, reason TEXT, route TEXT, record TEXT, updated TEXT)"""


def connect(db: str) -> sqlite3.Connection:
    conn = sqlite3.connect(db)
    conn.execute(TABLE)
    return conn


def queue(conn, path: str, sha: str, retry_failed: bool) -> None:
    """New, changed, or (on request) failed files become QUEUED. Finished files stay as they are."""
    old = conn.execute("SELECT sha, status FROM batch_files WHERE path=?", (path,)).fetchone()
    if old is None or old[0] != sha or (retry_failed and old[1] == "FAILED"):
        conn.execute("INSERT OR REPLACE INTO batch_files (path, sha, status) VALUES (?, ?, 'QUEUED')", (path, sha))


def mark(conn, path, status, reason=None, route=None, record=None) -> None:
    conn.execute("UPDATE batch_files SET status=?, reason=?, route=?, record=?, updated=? WHERE path=?",
                 (status, reason, route, record, datetime.now(timezone.utc).isoformat(timespec="seconds"), path))
    conn.commit()


def status_of(conn, paths: set) -> dict:
    return {p: s for p, s in conn.execute("SELECT path, status FROM batch_files") if p in paths}


def twin_of(conn, sha: str, path: str):
    """Another finished file with exactly the same content, if any."""
    row = conn.execute("SELECT path FROM batch_files WHERE sha=? AND status='DONE' AND path!=?", (sha, path)).fetchone()
    return row[0] if row else None
