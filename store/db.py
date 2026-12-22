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
CREATE TABLE IF NOT EXISTS assessments (
    doc_id TEXT PRIMARY KEY REFERENCES documents(doc_id), decision TEXT NOT NULL,
    payload TEXT NOT NULL, at TEXT NOT NULL);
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


def _insert_extraction(conn: sqlite3.Connection, result: dict) -> bool:
    """Insert without committing. Returns False for a duplicate file."""
    doc_id = result["doc_id"]
    cur = conn.execute("INSERT OR IGNORE INTO documents VALUES (?, ?, ?)",
                       (doc_id, result["source_name"], now()))
    if cur.rowcount == 0:
        return False
    conn.execute("INSERT INTO extractions VALUES (?, ?)", (doc_id, json.dumps(result)))
    for table, key in (("events", "event_id"), ("claims", "claim_id")):
        for item in result.get(table, []):
            conn.execute(f"INSERT INTO {table} VALUES (?, ?, ?)", (doc_id, item[key], json.dumps(item)))
    return True


def save_extraction(conn: sqlite3.Connection, result: dict) -> bool:
    """Store one ExtractionResult (as a dict). Returns False for a duplicate file."""
    with conn:
        return _insert_extraction(conn, result)


def save_processed(conn: sqlite3.Connection, result: dict, assessment: dict, actor: str = "system") -> bool:
    """Atomically store extraction, rule results, assessment and an audit entry.
    Returns False (and changes nothing) for a duplicate file. Any database error rolls everything back."""
    from store import audit  # local import: audit itself imports this module

    with conn:
        if not _insert_extraction(conn, result):
            return False
        _insert_rule_results(conn, result["doc_id"], assessment["rules"])
        conn.execute("INSERT INTO assessments VALUES (?, ?, ?, ?)",
                     (result["doc_id"], assessment["decision"], json.dumps(assessment), now()))
        audit.log(conn, actor, "ingest", commit=False, doc_id=result["doc_id"],
                  source_name=result["source_name"], decision=assessment["decision"],
                  reasons=assessment["reasons"])
    return True


def has_document(conn: sqlite3.Connection, doc_id: str) -> bool:
    return conn.execute("SELECT 1 FROM documents WHERE doc_id = ?", (doc_id,)).fetchone() is not None


def get_extraction(conn: sqlite3.Connection, doc_id: str) -> dict | None:
    row = conn.execute("SELECT payload FROM extractions WHERE doc_id = ?", (doc_id,)).fetchone()
    return json.loads(row["payload"]) if row else None


def _insert_rule_results(conn: sqlite3.Connection, doc_id: str, results: list[dict]) -> None:
    conn.execute("DELETE FROM rule_results WHERE doc_id = ?", (doc_id,))
    conn.executemany(
        "INSERT INTO rule_results VALUES (?, ?, ?, ?, ?, ?)",
        [(doc_id, r["rule_id"], r.get("event_id"), r["status"], r["severity"], r["message"])
         for r in results])


def save_rule_results(conn: sqlite3.Connection, doc_id: str, results: list[dict]) -> None:
    with conn:
        _insert_rule_results(conn, doc_id, results)


def list_extractions(conn: sqlite3.Connection) -> list[dict]:
    """All stored ExtractionResults as dicts, in a stable order."""
    rows = conn.execute("SELECT payload FROM extractions ORDER BY doc_id").fetchall()
    return [json.loads(r["payload"]) for r in rows]


def add_edge(conn: sqlite3.Connection, new_id: str, old_id: str, source: str = "certificate",
             certificate: dict | None = None) -> bool:
    """Record an accepted supersession edge (new replaces old). Returns False if it already exists.
    The certificate check that decides whether an edge may be added is P3; this only stores it."""
    if source not in ("certificate", "human"):
        raise ValueError("edge source must be 'certificate' or 'human'")
    with conn:
        cur = conn.execute("INSERT OR IGNORE INTO edges VALUES (?, ?, ?, ?)",
                           (new_id, old_id, source, json.dumps(certificate or {})))
    return cur.rowcount == 1


def list_edges(conn: sqlite3.Connection) -> list[dict]:
    rows = conn.execute("SELECT new_id, old_id, source, certificate FROM edges ORDER BY new_id, old_id").fetchall()
    return [{**dict(r), "certificate": json.loads(r["certificate"])} for r in rows]


def get_assessment(conn: sqlite3.Connection, doc_id: str) -> dict | None:
    row = conn.execute("SELECT payload FROM assessments WHERE doc_id = ?", (doc_id,)).fetchone()
    return json.loads(row["payload"]) if row else None


def list_documents(conn: sqlite3.Connection, decision: str | None = None) -> list[dict]:
    """Documents with their stored decision, oldest first. `decision` filters (e.g. 'REVIEW' for the queue)."""
    sql = ("SELECT d.doc_id, d.source_name, d.added_at, a.decision FROM documents d "
           "LEFT JOIN assessments a ON a.doc_id = d.doc_id")
    args: tuple = ()
    if decision:
        sql += " WHERE a.decision = ?"
        args = (decision,)
    return [dict(r) for r in conn.execute(sql + " ORDER BY d.added_at, d.doc_id", args).fetchall()]


def find_doc_ids(conn: sqlite3.Connection, prefix: str) -> list[str]:
    """Doc ids starting with `prefix`; an exact id wins over longer matches."""
    prefix = prefix.strip().lower()
    if not prefix:
        return []
    ids = [r["doc_id"] for r in conn.execute("SELECT doc_id FROM documents ORDER BY doc_id")]
    return [prefix] if prefix in ids else [i for i in ids if i.startswith(prefix)]
