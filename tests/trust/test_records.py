import json
import sqlite3

from store.records import save_record


def make_record(route="AUTO_ACCEPT", doc_id="doc-001"):
    return {
        "doc_id": doc_id,
        "source_name": "receipt.pdf",
        "doc_type": "receipt",
        "supported": True,
        "fields": {"total": 693},
        "route": route,
        "route_reasons": [],
    }


def test_auto_accepted_record_is_stored(tmp_path):
    conn = sqlite3.connect(str(tmp_path / "batch.db"))
    record = make_record()

    assert save_record(conn, record) is True

    row = conn.execute(
        "SELECT route, status, payload FROM processed_records WHERE doc_id = ?",
        ("doc-001",),
    ).fetchone()

    assert row[0] == "AUTO_ACCEPT"
    assert row[1] == "AUTO_ACCEPTED"
    assert json.loads(row[2]) == record

    conn.close()


def test_human_review_record_is_stored_as_pending(tmp_path):
    conn = sqlite3.connect(str(tmp_path / "batch.db"))
    record = make_record(route="HUMAN_REVIEW")

    assert save_record(conn, record) is True

    row = conn.execute(
        "SELECT route, status FROM processed_records WHERE doc_id = ?",
        ("doc-001",),
    ).fetchone()

    assert row == ("HUMAN_REVIEW", "PENDING")

    conn.close()


def test_duplicate_record_is_not_inserted_twice(tmp_path):
    conn = sqlite3.connect(str(tmp_path / "batch.db"))

    original = make_record()
    duplicate = make_record(route="HUMAN_REVIEW")

    assert save_record(conn, original) is True
    assert save_record(conn, duplicate) is False

    count = conn.execute(
        "SELECT COUNT(*) FROM processed_records"
    ).fetchone()[0]

    row = conn.execute(
        "SELECT route, status FROM processed_records WHERE doc_id = ?",
        ("doc-001",),
    ).fetchone()

    assert count == 1
    assert row == ("AUTO_ACCEPT", "AUTO_ACCEPTED")

    conn.close()
