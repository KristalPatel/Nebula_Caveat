"""Document-level decision: AUTO_ACCEPT, REVIEW or REJECT, with explicit reason codes.

    assess(result, store, policy) -> Assessment

Pipeline for one notice: R01-R14 -> event matching -> ledger -> decision. Conservative by design: anything
unresolved, ambiguous, contested, unreadable or low-confidence goes to REVIEW; nothing is accepted by default.

Reason strings look like "CODE: explanation". Codes:

REJECT   SCHEMA_INVALID, UNSUPPORTED_DOCUMENT, NO_CONTENT
REVIEW   TYPE_NEEDS_REVIEW, CRITICAL_RULE_FAILED, FIELD_MISSING, FIELD_UNREADABLE, LOW_CONFIDENCE, AMBIGUOUS_EVENT_MATCH,
         IDENTITY_CONFLICT, AMBIGUOUS_CLAIM_TARGET, ORPHAN_CLAIM, UNRESOLVED_CLAIM, CONTESTED, ISSUER_MISSING,
         ISSUER_UNKNOWN
ACCEPT   ALL_CHECKS_PASSED
NOTE     WARNING_RULE_FAILED (informational, never changes the decision)

Certificates (P3) are not implemented: certificates is always []. Until they exist a change claim can never
supersede anything, so a notice that changes another one is CONTESTED and goes to review.
"""
from __future__ import annotations

import sqlite3
from typing import Iterable, Optional, Sequence

from pydantic import ValidationError

from contracts.schemas import Assessment, ExtractionResult
from store import db
from trust.ledger import CONTESTED, Edge, Ledger, build_ledger
from trust.matcher import field_value
from trust.policy import Policy
from trust.rules import run_rules

REJECT_CODES = ("SCHEMA_INVALID", "UNSUPPORTED_DOCUMENT", "NO_CONTENT")
NO_VENUE_OR_TIME = {"DEADLINE"}                 # a deadline is a date, not a sitting
DEADLINE_FIELDS = ("audience", "date")
# Only academic schedules (and results with no type, as before contract 1.1) can be accepted without a person.
AUTO_TYPES = {None, "academic_schedule"}


def reason_code(reason: str) -> str:
    return reason.split(":", 1)[0]


def _audience_ok(a) -> bool:
    return bool(a.programme and (a.year is not None or a.semester is not None) and a.branches)


def _field_reasons(result: ExtractionResult, policy: Policy) -> list[str]:
    out = []
    for e in result.events:
        wanted = DEADLINE_FIELDS if e.activity in NO_VENUE_OR_TIME else policy.critical_fields
        for name in wanted:
            if name not in policy.critical_fields:
                continue
            if name == "audience":
                if not _audience_ok(e.audience):
                    out.append(f"FIELD_MISSING: {e.event_id} audience is incomplete (programme, year or semester, branches)")
                continue
            f = getattr(e, name)
            if f.state.value == "unreadable":
                out.append(f"FIELD_UNREADABLE: {e.event_id} {name} could not be read")
            elif f.state.value != "present" or not f.value:
                out.append(f"FIELD_MISSING: {e.event_id} {name} was not found")
            elif f.confidence is None or f.confidence < policy.confidence_threshold:
                got = "unknown" if f.confidence is None else f"{f.confidence:.2f}"
                out.append(f"LOW_CONFIDENCE: {e.event_id} {name} confidence {got} is below {policy.confidence_threshold:.2f}")
    for f in result.fields:
        if f.state.value == "unreadable":
            out.append(f"FIELD_UNREADABLE: {f.name} could not be read")
        elif f.state.value != "present" or not f.value:
            out.append(f"FIELD_MISSING: {f.name} was not found")
        elif f.confidence is None or f.confidence < policy.confidence_threshold:
            got = "unknown" if f.confidence is None else f"{f.confidence:.2f}"
            out.append(f"LOW_CONFIDENCE: {f.name} confidence {got} is below {policy.confidence_threshold:.2f}")
    return out


def _context(store: Optional[sqlite3.Connection], exclude: str):
    if store is None:
        return [], []
    others = []
    for raw in db.list_extractions(store):
        if raw.get("doc_id") == exclude:
            continue
        try:
            others.append(ExtractionResult.model_validate(raw))
        except ValidationError:
            continue                                   # a damaged stored row must not break a new upload
    edges = [Edge(e["new_id"], e["old_id"], e["source"]) for e in db.list_edges(store)]
    return others, edges


def assess(result: ExtractionResult | dict, store: Optional[sqlite3.Connection] = None,
           policy: Optional[Policy] = None) -> Assessment:
    """Assess one notice against everything already held in `store` (a connection; None = nothing held)."""
    raw_id = result.doc_id if isinstance(result, ExtractionResult) else str((result or {}).get("doc_id", ""))
    exclude = raw_id
    others, edges = _context(store, exclude)
    return assess_with_context(result, others, edges, policy)


def assess_with_context(result: ExtractionResult | dict, others: Sequence[ExtractionResult] = (),
                        edges: Iterable = (), policy: Optional[Policy] = None) -> Assessment:
    """Same decision logic with the held notices and edges passed in (no database)."""
    policy = policy or Policy()
    try:
        res = result if isinstance(result, ExtractionResult) else ExtractionResult.model_validate(result)
    except ValidationError as err:
        raw_id = str((result or {}).get("doc_id", "")) if isinstance(result, dict) else ""
        return Assessment(doc_id=raw_id, decision="REJECT",
                          reasons=[f"SCHEMA_INVALID: output does not match the contract ({err.error_count()} errors)"],
                          rules=run_rules(result), matches=[], certificates=[], conflicts=[])
    others = [o for o in others if o.doc_id != res.doc_id]
    rules = run_rules(res, others)
    if not res.supported:
        return Assessment(doc_id=res.doc_id, decision="REJECT", rules=rules, matches=[], certificates=[], conflicts=[],
                          reasons=[f"UNSUPPORTED_DOCUMENT: {res.unsupported_reason or 'document type not supported'}"])
    if not res.events and not res.claims and not res.fields and res.doc_type in AUTO_TYPES:
        return Assessment(doc_id=res.doc_id, decision="REJECT", rules=rules, matches=[], certificates=[], conflicts=[],
                          reasons=["NO_CONTENT: no events and no change claims were found in this notice"])

    ledger = build_ledger([*others, res], edges)
    mine_events = {e.event_id for e in res.events}
    mine_claims = {c.claim_id for c in res.claims if c.kind != "REFERENCES"}
    review: list[str] = []
    notes: list[str] = []

    for r in rules:
        if r.status != "fail":
            continue
        where = f" on {r.event_id}" if r.event_id else ""
        if r.severity == "critical":
            review.append(f"CRITICAL_RULE_FAILED: {r.rule_id}{where}: {r.message}")
        else:
            notes.append(f"WARNING_RULE_FAILED: {r.rule_id}{where}: {r.message}")
    review += _field_reasons(res, policy)
    if res.doc_type not in AUTO_TYPES:
        review.append(f"TYPE_NEEDS_REVIEW: {res.doc_type} documents are always checked by a person")

    issuer = field_value(res.issuer)
    if not issuer:
        review.append("ISSUER_MISSING: the issuing authority could not be read")
    elif policy.known_issuers and issuer.strip().lower() not in {i.strip().lower() for i in policy.known_issuers}:
        review.append(f"ISSUER_UNKNOWN: {issuer} is not a listed issuer")

    for a, b, why in ledger.ambiguous_events:
        if a in mine_events or b in mine_events:
            review.append(f"AMBIGUOUS_EVENT_MATCH: {a} and {b} may be the same event ({'; '.join(why)})")
    for cid, candidates in ledger.ambiguous_claims.items():
        if cid in mine_claims:
            review.append(f"AMBIGUOUS_CLAIM_TARGET: claim {cid} could refer to {', '.join(candidates)}")
    for cid in ledger.orphan_claims:
        if cid in mine_claims:
            review.append(f"ORPHAN_CLAIM: claim {cid} changes a notice that is not held")
    for cid, why in ledger.unusable_claims.items():
        if cid in mine_claims:
            review.append(f"UNRESOLVED_CLAIM: claim {cid}: {why}")

    relevant = sorted({ledger.event_subject[e] for e in mine_events if e in ledger.event_subject}
                      | {ledger.claim_subject[c] for c in mine_claims if c in ledger.claim_subject})
    conflicts = []
    for sid in relevant:
        subj = ledger.subjects[sid]
        if subj.identity_conflict:
            review.append(f"IDENTITY_CONFLICT: {sid} groups events that do not all match each other")
        for fname, resolution in sorted(subj.fields.items()):
            if resolution.state == CONTESTED:
                conflict = _conflict(subj, fname, resolution, [*others, res])
                shown = " vs ".join(_describe(v) for v in conflict["values"]) or ", ".join(resolution.live)
                review.append(f"CONTESTED: {conflict['subject']} {fname} has competing values: {shown}")
                conflicts.append(conflict)

    if review:
        decision, reasons = "REVIEW", sorted(set(review)) + sorted(set(notes))
    else:
        decision = "AUTO_ACCEPT"
        reasons = ["ALL_CHECKS_PASSED: every rule, field, match and ledger check passed"] + sorted(set(notes))
    return Assessment(doc_id=res.doc_id, decision=decision, reasons=reasons, rules=rules,
                      matches=_matches(res, ledger), certificates=[], conflicts=conflicts)


def _conflict(subj, fname: str, resolution, docs) -> dict:
    """Every competing value with the notice and text it came from (contract Conflict, plus the ledger ids)."""
    found = {}
    for d in docs:
        for e in d.events:
            f = getattr(e, fname)
            found[e.event_id] = (d, f.value, f.evidence, field_value(e.course_code))
        for c in d.claims:
            value = "cancelled" if c.kind == "CANCELS" else c.new_value
            found[c.claim_id] = (d, value, c.evidence, None)
    values, code = [], None
    for i in resolution.live:
        if i not in found:
            continue
        d, value, evidence, course = found[i]
        code = code or course
        values.append({"value": value, "doc_id": d.doc_id, "source_name": d.source_name,
                       "evidence": evidence.model_dump() if evidence else None})
    one_doc = len({v["doc_id"] for v in values}) == 1
    return {"subject": code or subj.subject_id, "field": fname,
            "kind": "within_document" if one_doc else "cross_document", "values": values,
            "explanation": "; ".join(resolution.notes) or "Different values are stated and none is shown to replace the other.",
            "subject_id": subj.subject_id, "live": list(resolution.live), "notes": list(resolution.notes)}


def _describe(v: dict) -> str:
    e = v["evidence"]
    where = f", page {e['page']}: \"{e['snippet']}\"" if e else ""
    return f"{v['value']} ({v['source_name']}{where})"


def _matches(res: ExtractionResult, ledger: Ledger) -> list[dict]:
    out = []
    for e in res.events:
        sid = ledger.event_subject.get(e.event_id)
        subj = ledger.subjects.get(sid)
        out.append({"type": "event", "event_id": e.event_id, "subject": sid,
                    "subject_state": subj.state if subj else None,
                    "same_event_as": [i for i in (subj.event_ids if subj else ()) if i != e.event_id],
                    "ambiguous_with": sorted(b if a == e.event_id else a
                                             for a, b, _ in ledger.ambiguous_events if e.event_id in (a, b))})
    for c in res.claims:
        if c.kind == "REFERENCES":
            outcome, sid, cands = "no_change_asserted", None, []
        elif c.claim_id in ledger.claim_subject:
            outcome, sid, cands = "attached", ledger.claim_subject[c.claim_id], []
        elif c.claim_id in ledger.ambiguous_claims:
            outcome, sid, cands = "ambiguous", None, ledger.ambiguous_claims[c.claim_id]
        else:
            outcome, sid, cands = "orphan", None, []
        out.append({"type": "claim", "claim_id": c.claim_id, "kind": c.kind, "outcome": outcome,
                    "subject": sid, "candidates": cands})
    return out
