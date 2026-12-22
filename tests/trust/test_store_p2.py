import sqlite3

import pytest

from store import audit, db

from .factories import doc


def result(d="d1", **kw):
    return doc(d, **kw).model_dump(mode="json")


def assessment(decision="AUTO_ACCEPT"):
    return {"doc_id": "d1", "decision": decision, "reasons": ["ALL_CHECKS_PASSED: ok"],
            "rules": [{"rule_id": "R01", "status": "pass", "severity": "critical", "message": "ok", "event_id": None}],
            "matches": [], "certificates": [], "conflicts": []}


@pytest.fixture
def conn(tmp_path):
    c = db.connect(str(tmp_path / "t.db"))
    yield c
    c.close()


def test_save_processed_stores_everything_in_one_go(conn):
    assert db.save_processed(conn, result(), assessment(), actor="shreya") is True
    assert db.get_extraction(conn, "d1")["doc_id"] == "d1"
    assert db.get_assessment(conn, "d1")["decision"] == "AUTO_ACCEPT"
    assert conn.execute("SELECT COUNT(*) FROM rule_results").fetchone()[0] == 1
    entry = audit.history(conn)[-1]
    assert entry["actor"] == "shreya" and entry["action"] == "ingest" and entry["details"]["doc_id"] == "d1"


def test_duplicate_changes_nothing_not_even_the_audit_log(conn):
    db.save_processed(conn, result(), assessment())
    before = [conn.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in ("documents", "events", "assessments", "audit_log")]
    assert db.save_processed(conn, result(), assessment("REVIEW")) is False
    after = [conn.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in ("documents", "events", "assessments", "audit_log")]
    assert before == after and db.get_assessment(conn, "d1")["decision"] == "AUTO_ACCEPT"


def test_a_failure_part_way_rolls_everything_back(conn):
    bad = assessment()
    del bad["decision"]
    with pytest.raises(KeyError):
        db.save_processed(conn, result(), bad)
    assert conn.execute("SELECT COUNT(*) FROM documents").fetchone()[0] == 0
    assert conn.execute("SELECT COUNT(*) FROM events").fetchone()[0] == 0
    assert audit.history(conn) == []


def test_closed_connection_raises_a_sqlite_error(tmp_path):
    c = db.connect(str(tmp_path / "t.db"))
    c.close()
    with pytest.raises(sqlite3.Error):
        db.save_processed(c, result(), assessment())


def test_read_only_database_raises_a_sqlite_error(tmp_path):
    path = str(tmp_path / "ro.db")
    db.connect(path).close()
    ro = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    ro.row_factory = sqlite3.Row
    with pytest.raises(sqlite3.Error):
        db.save_processed(ro, result(), assessment())


def test_garbage_file_is_not_a_database(tmp_path):
    path = tmp_path / "junk.db"
    path.write_bytes(b"this is not sqlite" * 50)
    with pytest.raises(sqlite3.DatabaseError):
        db.connect(str(path))


def test_old_databases_gain_the_assessments_table(tmp_path):
    path = str(tmp_path / "old.db")
    c = sqlite3.connect(path)
    c.executescript("CREATE TABLE documents (doc_id TEXT PRIMARY KEY, source_name TEXT NOT NULL, added_at TEXT NOT NULL);")
    c.close()
    assert db.connect(path).execute("SELECT COUNT(*) FROM assessments").fetchone()[0] == 0


def test_list_extractions_is_stable(conn):
    for name in ("b", "a", "c"):
        db.save_extraction(conn, result(name))
    assert [r["doc_id"] for r in db.list_extractions(conn)] == ["a", "b", "c"]


def test_edges_round_trip_and_reject_bad_source(conn):
    assert db.add_edge(conn, "n", "o", "human", {"reviewer": "shreya"}) is True
    assert db.add_edge(conn, "n", "o", "human") is False
    assert db.list_edges(conn) == [{"new_id": "n", "old_id": "o", "source": "human", "certificate": {"reviewer": "shreya"}}]
    with pytest.raises(ValueError):
        db.add_edge(conn, "x", "y", "magic")


def test_list_documents_and_queue_filter(conn):
    db.save_processed(conn, result("a"), {**assessment("AUTO_ACCEPT"), "doc_id": "a"})
    db.save_processed(conn, result("b"), {**assessment("REVIEW"), "doc_id": "b"})
    assert [d["doc_id"] for d in db.list_documents(conn)] == ["a", "b"]
    assert [d["doc_id"] for d in db.list_documents(conn, "REVIEW")] == ["b"]


def test_prefix_lookup(conn):
    for name in ("abc123", "abc456", "xyz"):
        db.save_extraction(conn, result(name))
    assert db.find_doc_ids(conn, "xy") == ["xyz"]
    assert db.find_doc_ids(conn, "abc") == ["abc123", "abc456"]
    assert db.find_doc_ids(conn, "abc123") == ["abc123"]
    assert db.find_doc_ids(conn, "") == [] and db.find_doc_ids(conn, "nope") == []
    assert db.find_doc_ids(conn, "%") == []


def test_audit_log_stays_append_only_after_p2(conn):
    db.save_processed(conn, result(), assessment())
    with pytest.raises(sqlite3.DatabaseError):
        conn.execute("DELETE FROM audit_log")
