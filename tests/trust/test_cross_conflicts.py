import json
import sqlite3

from store.records import save_record
from trust.cross_conflicts import check_cross_document_conflicts

from .factories import claim, doc


def processed(extraction):
    return {
        "doc_id": extraction.doc_id,
        "source_name": extraction.source_name,
        "doc_type": extraction.doc_type,
        "route": "AUTO_ACCEPT",
        "route_reasons": [],
        "conflicts": [],
        "extraction": extraction.model_dump(mode="json"),
    }


def test_conflicting_corrigendum_moves_both_documents_to_review(tmp_path):
    conn = sqlite3.connect(str(tmp_path / "batch.db"))

    original = doc("d1")
    corrigendum = doc(
        "d2",
        ref="SVNIT/Acad/EndSem/231/2026-27",
        events=[],
        claims=[claim("d2:C1")],
    )

    assert save_record(conn, processed(original)) is True
    assert save_record(conn, processed(corrigendum)) is True

    result = check_cross_document_conflicts(conn)

    assert set(result["affected_doc_ids"]) == {"d1", "d2"}
    assert result["conflicts"]

    for doc_id in ("d1", "d2"):
        row = conn.execute(
            """
            SELECT route, status, payload
            FROM processed_records
            WHERE doc_id = ?
            """,
            (doc_id,),
        ).fetchone()

        assert row[0] == "HUMAN_REVIEW"
        assert row[1] == "PENDING"

        payload = json.loads(row[2])
        assert payload["route"] == "HUMAN_REVIEW"
        assert payload["cross_document_conflicts"]

    conn.close()


def test_matching_documents_do_not_create_conflicts(tmp_path):
    conn = sqlite3.connect(str(tmp_path / "batch.db"))

    first = doc("d1")
    second = doc("d2")

    save_record(conn, processed(first))
    save_record(conn, processed(second))

    result = check_cross_document_conflicts(conn)

    assert result["conflicts"] == []
    assert result["affected_doc_ids"] == []

    count = conn.execute(
        """
        SELECT COUNT(*)
        FROM processed_records
        WHERE status = 'AUTO_ACCEPTED'
        """
    ).fetchone()[0]

    assert count == 2

    conn.close()


def test_rechecking_conflicts_does_not_duplicate_reasons(tmp_path):
    conn = sqlite3.connect(str(tmp_path / "batch.db"))

    original = doc("d1")
    corrigendum = doc(
        "d2",
        ref="SVNIT/Acad/EndSem/231/2026-27",
        events=[],
        claims=[claim("d2:C1")],
    )

    save_record(conn, processed(original))
    save_record(conn, processed(corrigendum))

    check_cross_document_conflicts(conn)

    before = conn.execute(
        "SELECT payload FROM processed_records WHERE doc_id = 'd1'"
    ).fetchone()

    before_payload = json.loads(before[0])

    check_cross_document_conflicts(conn)

    after = conn.execute(
        "SELECT payload FROM processed_records WHERE doc_id = 'd1'"
    ).fetchone()

    after_payload = json.loads(after[0])

    assert after_payload["route"] == "HUMAN_REVIEW"
    assert after_payload["route_reasons"] == before_payload["route_reasons"]
    assert (
        after_payload["cross_document_conflicts"]
        == before_payload["cross_document_conflicts"]
    )

    conn.close()
