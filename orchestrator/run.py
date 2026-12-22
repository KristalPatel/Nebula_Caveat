"""File -> ExtractionResult -> validation -> matching -> resolution -> assessment -> store.

    outcome = ingest("notice.pdf", conn)

Predictable failures become UserError with a plain message; internal tracebacks are never the user's problem.
Perception (A) is called through perception.pipeline.process, which never raises. Everything is stored in one
transaction, so a failure leaves the database exactly as it was."""
from __future__ import annotations

import os
import sqlite3
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

from contracts.schemas import ExtractionResult
from perception import pipeline
from perception.intake import sha256_of
from store import db
from trust.assess import assess, reason_code
from trust.policy import Policy


class UserError(Exception):
    """A problem the person can understand and act on."""


class IngestError(UserError):
    pass


@dataclass
class IngestOutcome:
    status: str                      # "ingested" | "duplicate"
    doc_id: str
    source_name: str
    decision: Optional[str]
    reasons: list = field(default_factory=list)
    events: int = 0
    claims: int = 0
    seconds: float = 0.0
    message: str = ""

    def as_dict(self) -> dict:
        return dict(self.__dict__)


def db_message(err: Exception) -> str:
    return (f"The database could not be used ({err}). Check that the file is a CAVEAT database, "
            "that you can write to it, and that no other program has it locked. Nothing was stored.")


def open_store(path: str) -> sqlite3.Connection:
    try:
        return db.connect(path)
    except (sqlite3.Error, OSError) as err:
        raise UserError(db_message(err)) from err


def _check_file(path: Path) -> None:
    if not path.exists():
        raise IngestError(f"File not found: {path}")
    if path.is_dir():
        raise IngestError(f"{path} is a folder. Give the path of a notice file (PDF, PNG or JPG).")
    if not os.access(path, os.R_OK):
        raise IngestError(f"{path} cannot be read. Check the file permissions.")


def ingest(path, conn: sqlite3.Connection, policy: Optional[Policy] = None, *, preprocess: bool = True,
           actor: str = "cli") -> IngestOutcome:
    p = Path(str(path))
    _check_file(p)
    try:
        sha = sha256_of(p)
    except OSError as err:
        raise IngestError(f"{p} could not be read ({err.strerror or err}).") from err
    try:
        if db.has_document(conn, sha):
            stored = db.get_assessment(conn, sha) or {}
            return IngestOutcome("duplicate", sha, p.name, stored.get("decision"), stored.get("reasons", []),
                                 message="This exact file is already held. Nothing was changed.")
        result = pipeline.process(p, preprocess=preprocess)
    except sqlite3.Error as err:
        raise IngestError(db_message(err)) from err
    except Exception as err:  # noqa: BLE001  perception promises not to raise; if it does, say so plainly
        raise IngestError(f"{p.name} could not be processed ({type(err).__name__}). Nothing was stored.") from err
    if not isinstance(result, ExtractionResult):
        raise IngestError(f"{p.name} could not be processed. Nothing was stored.")
    if not result.doc_id:
        result = result.model_copy(update={"doc_id": sha})         # e.g. an empty file has no hash from intake
    try:
        assessment = assess(result, conn, policy)
        added = db.save_processed(conn, result.model_dump(mode="json"), assessment.model_dump(mode="json"), actor)
    except sqlite3.Error as err:
        raise IngestError(db_message(err)) from err
    if not added:
        return IngestOutcome("duplicate", result.doc_id, p.name, None,
                             message="This exact file is already held. Nothing was changed.")
    return IngestOutcome("ingested", result.doc_id, result.source_name, assessment.decision, assessment.reasons,
                         len(result.events), len(result.claims), result.seconds)


def queue(conn: sqlite3.Connection) -> list[dict]:
    """Notices waiting for a human, oldest first."""
    try:
        rows = db.list_documents(conn, "REVIEW")
        for r in rows:
            r["reasons"] = (db.get_assessment(conn, r["doc_id"]) or {}).get("reasons", [])
        return rows
    except sqlite3.Error as err:
        raise UserError(db_message(err)) from err


def resolve_doc_id(conn: sqlite3.Connection, ref: str) -> str:
    try:
        ids = db.find_doc_ids(conn, ref)
    except sqlite3.Error as err:
        raise UserError(db_message(err)) from err
    if not ids:
        raise UserError(f"No held notice starts with '{ref}'. Run the queue or ingest command first.")
    if len(ids) > 1:
        raise UserError(f"'{ref}' matches {len(ids)} notices; type more of the id: " + ", ".join(i[:12] for i in ids))
    return ids[0]


def show(conn: sqlite3.Connection, ref: str, policy: Optional[Policy] = None) -> dict:
    """One held notice: what was read, what was decided then, and what would be decided now."""
    doc_id = resolve_doc_id(conn, ref)
    try:
        raw = db.get_extraction(conn, doc_id)
        stored = db.get_assessment(conn, doc_id)
        edges = db.list_edges(conn)
        current = assess(raw, conn, policy)
    except sqlite3.Error as err:
        raise UserError(db_message(err)) from err
    return {"doc_id": doc_id, "extraction": raw, "stored_assessment": stored,
            "current_assessment": current.model_dump(mode="json"), "edges": edges,
            "changed_since_upload": bool(stored) and (stored["decision"] != current.decision
                                                      or sorted(map(reason_code, stored["reasons"]))
                                                      != sorted(map(reason_code, current.reasons)))}
