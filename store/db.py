"""SQLite storage. The ledger is derived from claims and edges, never stored."""
import json
import sqlite3
from datetime import datetime, timezone

SCHEMA = """
CREATE TABLE IF NOT EXISTS documents (
    doc_id TEXT PRIMARY KEY, source_name TEXT NOT NULL, added_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS extractions (
    doc_id TEXT PRIMARY KEY REFERENCES documents(doc_id), payload TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS events (
    doc_id TEXT NOT NULL REFERENCES documents(doc_id), event_id TEXT NOT NULL,
    payload TEXT NOT NULL, PRIMARY KEY (doc_id, event_id));
CREATE TABLE IF NOT EXISTS claims (
    doc_id TEXT NOT NULL REFERENCES documents(doc_id), claim_id TEXT NOT NULL,
    payload TEXT NOT NULL, PRIMARY KEY (doc_id, claim_id));
CREATE TABLE IF NOT EXISTS edges (
    new_id TEXT NOT NULL, old_id TEXT NOT NULL, source TEXT NOT NULL DEFAULT 'certificate',
    certificate TEXT NOT NULL, PRIMARY KEY (new_id, old_id));
CREATE TABLE IF NOT EXISTS rule_results (
    doc_id TEXT NOT NULL REFERENCES documents(doc_id), rule_id TEXT NOT NULL,
    event_id TEXT, status TEXT NOT NULL, severity TEXT NOT NULL, message TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS reviews (
    id INTEGER PRIMARY KEY, doc_id TEXT NOT NULL REFERENCES documents(doc_id),
    reviewer TEXT NOT NULL, action TEXT NOT NULL, note TEXT NOT NULL, at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS audit_log (
    id INTEGER PRIMARY KEY, at TEXT NOT NULL, actor TEXT NOT NULL,
    action TEXT NOT NULL, details TEXT NOT NULL);
CREATE TRIGGER IF NOT EXISTS audit_no_update BEFORE UPDATE ON audit_log
BEGIN SELECT RAISE(ABORT, 'audit_log is append only'); END;
CREATE TRIGGER IF NOT EXISTS audit_no_delete BEFORE DELETE ON audit_log
BEGIN SELECT RAISE(ABORT, 'audit_log is append only'); END;
"""


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def connect(path: str = "caveat.db") -> sqlite3.Connection:
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.executescript(SCHEMA)
    return conn


def save_extraction(conn: sqlite3.Connection, result: dict) -> bool:
    """Store one ExtractionResult (as a dict). Returns False for a duplicate file."""
    doc_id = result["doc_id"]
    with conn:
        cur = conn.execute(
            "INSERT OR IGNORE INTO documents VALUES (?, ?, ?)",
            (doc_id, result["source_name"], now()))
        if cur.rowcount == 0:
            return False
        conn.execute("INSERT INTO extractions VALUES (?, ?)", (doc_id, json.dumps(result)))
        for table, key in (("events", "event_id"), ("claims", "claim_id")):
            for item in result.get(table, []):
                conn.execute(f"INSERT INTO {table} VALUES (?, ?, ?)",
                             (doc_id, item[key], json.dumps(item)))
    return True


def get_extraction(conn: sqlite3.Connection, doc_id: str) -> dict | None:
    row = conn.execute("SELECT payload FROM extractions WHERE doc_id = ?", (doc_id,)).fetchone()
    return json.loads(row["payload"]) if row else None


def save_rule_results(conn: sqlite3.Connection, doc_id: str, results: list[dict]) -> None:
    with conn:
        conn.execute("DELETE FROM rule_results WHERE doc_id = ?", (doc_id,))
        conn.executemany(
            "INSERT INTO rule_results VALUES (?, ?, ?, ?, ?, ?)",
            [(doc_id, r["rule_id"], r.get("event_id"), r["status"], r["severity"], r["message"])
             for r in results])
