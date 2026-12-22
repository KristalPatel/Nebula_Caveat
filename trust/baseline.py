"""B0 resolution baseline: "the latest issue date wins". For comparison only; CAVEAT never uses it to decide.

It has no certificate, no abstention and no notion of a contested value: every supported notice is accepted and
the newest notice simply overwrites the older one. That is exactly the behaviour CAVEAT is compared against."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Sequence

from contracts.schemas import ExtractionResult
from trust.matcher import claim_course, field_value, norm_code

FIELDS = ("date", "start", "end", "venue")


@dataclass
class BaselineRecord:
    course_code: str | None
    activity: str
    values: dict = field(default_factory=dict)
    cancelled: bool = False
    source_doc: str = ""


def _issue_key(d: ExtractionResult):
    # notices without a readable issue date are treated as the oldest; doc_id breaks ties deterministically
    return (field_value(d.issue_date) or "", d.doc_id)


def baseline_resolve(docs: Sequence[ExtractionResult]) -> dict:
    """-> {(course_code, activity): BaselineRecord}. Events are keyed by course code and exam type only."""
    records: dict = {}
    for d in sorted((x for x in docs if x.supported), key=_issue_key):
        for e in d.events:
            code = norm_code(field_value(e.course_code))
            key = (code, e.activity) if code else (None, e.activity, d.doc_id, e.event_id)
            rec = BaselineRecord(code, e.activity, {f: field_value(getattr(e, f)) for f in FIELDS}, False, d.doc_id)
            records[key] = rec
        for c in d.claims:
            code = claim_course(c)
            if not code:
                continue
            for key, rec in records.items():
                if rec.course_code != code:
                    continue
                if c.kind == "CANCELS":
                    rec.cancelled, rec.source_doc = True, d.doc_id
                elif c.kind in ("CORRECTS", "SUPERSEDES", "EXTENDS") and c.field in FIELDS and c.new_value:
                    rec.values[c.field], rec.cancelled, rec.source_doc = c.new_value, False, d.doc_id
    return records


def baseline_decision(result: ExtractionResult) -> str:
    """The baseline never abstains: anything supported is accepted."""
    return "AUTO_ACCEPT" if result.supported and (result.events or result.claims) else "REJECT"
