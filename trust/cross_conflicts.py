"""Cross-document conflict detection using the existing trust ledger."""

import json
import sqlite3

from pydantic import ValidationError

from contracts.schemas import ExtractionResult
from trust.assess import assess_with_context


def _load_documents(conn):
    """Load valid supported extractions from Week 3 processed records."""
    exists = conn.execute(
        """
        SELECT 1
        FROM sqlite_master
        WHERE type = 'table' AND name = 'processed_records'
        """
    ).fetchone()

    if not exists:
        return [], {}

    documents = []
    payloads = {}

    rows = conn.execute(
        """
        SELECT doc_id, payload
        FROM processed_records
        ORDER BY doc_id
        """
    ).fetchall()

    for doc_id, raw_payload in rows:
        try:
            payload = json.loads(raw_payload)
            extraction = payload.get("extraction")

            if not isinstance(extraction, dict):
                continue

            result = ExtractionResult.model_validate(extraction)

            if result.doc_id != doc_id or not result.supported:
                continue

            documents.append(result)
            payloads[doc_id] = payload

        except (json.JSONDecodeError, ValidationError, TypeError, AttributeError):
            continue

    return documents, payloads


def check_cross_document_conflicts(conn: sqlite3.Connection) -> dict:
    """
    Compare every stored supported document against the complete dataset.

    Conflicting documents are moved to HUMAN_REVIEW with PENDING status.
    Existing extraction values are never overwritten.

    Returns:
        {
            "conflicts": [...],
            "affected_doc_ids": [...]
        }
    """
    documents, payloads = _load_documents(conn)

    if len(documents) < 2:
        return {"conflicts": [], "affected_doc_ids": []}

    found = {}

    # Recompute the ledger from the complete dataset for every document.
    for current in documents:
        others = [item for item in documents if item.doc_id != current.doc_id]

        assessment = assess_with_context(current, others)

        for conflict in assessment.conflicts:
            if conflict.get("kind") != "cross_document":
                continue

            doc_ids = sorted({
                value.get("doc_id")
                for value in conflict.get("values", [])
                if value.get("doc_id")
            })

            if len(doc_ids) < 2:
                continue

            key = json.dumps(conflict, sort_keys=True, ensure_ascii=False)
            found[key] = conflict

    conflicts = sorted(
        found.values(),
        key=lambda item: (
            item.get("subject", ""),
            item.get("field", ""),
            item.get("explanation", ""),
        ),
    )

    affected = {}

    for conflict in conflicts:
        for value in conflict.get("values", []):
            doc_id = value.get("doc_id")
            if doc_id:
                affected.setdefault(doc_id, []).append(conflict)

    # Update all affected records atomically.
    with conn:
        for doc_id, related in affected.items():
            payload = payloads[doc_id]

            payload["route"] = "HUMAN_REVIEW"
            payload["cross_document_conflicts"] = related

            reasons = payload.setdefault("route_reasons", [])

            for conflict in related:
                reason = (
                    "cross_document_conflict: "
                    + conflict.get("explanation", "Conflicting document values")
                )
                if reason not in reasons:
                    reasons.append(reason)

            conn.execute(
                """
                UPDATE processed_records
                SET route = 'HUMAN_REVIEW',
                    status = 'PENDING',
                    payload = ?
                WHERE doc_id = ?
                """,
                (json.dumps(payload, ensure_ascii=False), doc_id),
            )

    return {
        "conflicts": conflicts,
        "affected_doc_ids": sorted(affected),
    }
