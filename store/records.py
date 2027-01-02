"""Week 3 storage for processed documents and their routing status."""

import json
import sqlite3
from datetime import datetime, timezone


SCHEMA = """
CREATE TABLE IF NOT EXISTS processed_records (
    doc_id TEXT PRIMARY KEY,
    source_name TEXT NOT NULL,
    doc_type TEXT,
    route TEXT NOT NULL CHECK (
        route IN ('AUTO_ACCEPT', 'HUMAN_REVIEW')
    ),
    status TEXT NOT NULL CHECK (
        status IN ('AUTO_ACCEPTED', 'PENDING')
    ),
    payload TEXT NOT NULL,
    created_at TEXT NOT NULL
);
"""


def save_record(conn: sqlite3.Connection, record: dict) -> bool:
    """
    Store one processed document.

    AUTO_ACCEPT  -> AUTO_ACCEPTED
    HUMAN_REVIEW -> PENDING

    Returns False if the doc_id already exists.
    Does not commit; the caller controls the transaction.
    """
    if not isinstance(record, dict):
        raise TypeError("record must be a dictionary")

    doc_id = record.get("doc_id")
    source_name = record.get("source_name")
    route = record.get("route")

    if not doc_id:
        raise ValueError("record must contain a doc_id")

    if not source_name:
        raise ValueError("record must contain a source_name")

    statuses = {
        "AUTO_ACCEPT": "AUTO_ACCEPTED",
        "HUMAN_REVIEW": "PENDING",
    }

    if route not in statuses:
        raise ValueError(f"invalid document route: {route!r}")

    status = statuses[route]
    payload = json.dumps(record, ensure_ascii=False)
    created_at = datetime.now(timezone.utc).isoformat(timespec="seconds")

    conn.execute(SCHEMA)

    cursor = conn.execute(
        """
        INSERT OR IGNORE INTO processed_records
        (doc_id, source_name, doc_type, route, status, payload, created_at)
        VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        (
            doc_id,
            source_name,
            record.get("doc_type"),
            route,
            status,
            payload,
            created_at,
        ),
    )

    return cursor.rowcount == 1
