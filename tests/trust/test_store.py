import sqlite3

import pytest

from store import audit, db

DOC = {"doc_id": "abc", "source_name": "n.pdf", "events": [{"event_id": "e1"}], "claims": []}


def test_save_and_read(tmp_path):
    conn = db.connect(str(tmp_path / "t.db"))
    assert db.save_extraction(conn, DOC) is True
    assert db.get_extraction(conn, "abc") == DOC
    assert db.get_extraction(conn, "nope") is None


def test_duplicate_changes_nothing(tmp_path):
    conn = db.connect(str(tmp_path / "t.db"))
    db.save_extraction(conn, DOC)
    assert db.save_extraction(conn, DOC) is False
    assert conn.execute("SELECT COUNT(*) FROM events").fetchone()[0] == 1


@pytest.mark.parametrize("sql", ["DELETE FROM audit_log", "UPDATE audit_log SET actor = 'x'"])
def test_audit_is_append_only(tmp_path, sql):
    conn = db.connect(str(tmp_path / "t.db"))
    audit.log(conn, "shreya", "test", doc_id="abc")
    with pytest.raises(sqlite3.DatabaseError):
        conn.execute(sql)
    assert audit.history(conn)[0]["details"] == {"doc_id": "abc"}
