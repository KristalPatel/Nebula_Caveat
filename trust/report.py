"""Week 2 combined output for one or more files: fields, confidence, validation, conflicts, evidence."""
from __future__ import annotations
import re
from itertools import combinations
from pathlib import Path

from perception import pipeline
from trust.assess import assess_with_context
from trust.matcher import audience_relation

EVENT_FIELDS = ("course_code", "date", "weekday_printed", "start", "end", "venue")
NEGATIVE = re.compile(r"(?:Rs\.?|INR|₹)\s+[-−]\d|[-−](?:Rs\.?|INR|₹)\s*\d|:\s*[-−]\d")
SECOND = re.compile(r"second reading differs for (\w+): read '(.*?)', other reading '(.*?)'")


def _read(path):
    r = pipeline.process(path)
    if not r.supported and Path(path).suffix.lower() in (".png", ".jpg", ".jpeg", ".pdf"):
        raw = pipeline.process(path, preprocess=False)        # cleaning can ruin a clean image
        if raw.supported:
            raw.warnings.append("read without image preprocessing (the cleaned image was rejected)")
            return raw
    return r


def _side(r, x, name=None):
    return {"value": x.value, "source_name": name or r.source_name,
            "evidence": x.evidence.model_dump() if x.evidence else None}


def _conflict(subject, field, kind, a, b):
    return {"subject": subject, "field": field, "kind": kind, "values": [a, b],
            "explanation": f"{field} differs for {subject}: {a['value']} ({a['source_name']}) "
                           f"vs {b['value']} ({b['source_name']})"}


def cross_conflicts(results):
    out = []
    events = [(r, e) for r in results for e in r.events]
    for (r1, a), (r2, b) in combinations(events, 2):
        code = a.course_code.value
        if (not code or code != b.course_code.value or a.activity != b.activity
                or audience_relation(a.audience, b.audience) == "disjoint"):
            continue
        for f in ("date", "start", "end", "venue"):
            x, y = getattr(a, f), getattr(b, f)
            if x.value and y.value and x.value != y.value:
                kind = "within_document" if r1.doc_id == r2.doc_id else "cross_document"
                out.append(_conflict(code, f, kind, _side(r1, x), _side(r2, y)))
    for r1, r2 in combinations(results, 2):                   # same notice number, different amounts
        if not r1.ref_no.value or r1.ref_no.value != r2.ref_no.value:
            continue
        other = {f.name: f for f in r2.fields}
        for x in r1.fields:
            y = other.get(x.name)
            if y and x.value and y.value and x.value != y.value:
                out.append(_conflict(r1.ref_no.value, x.name, "cross_document", _side(r1, x), _side(r2, y)))
    return out


def attempt_conflicts(r):
    out = []
    for w in r.warnings:
        m = SECOND.match(w)
        if m and m.group(3) != "line not found":        # no second value is not a disagreement
            name, first, second = m.groups()
            out.append(_conflict(r.source_name, name, "cross_attempt",
                                 {"value": first, "source_name": "cleaned image", "evidence": None},
                                 {"value": second, "source_name": "original image (text near the match)", "evidence": None}))
    return out


def _values(r):
    for name in ("ref_no", "issue_date", "issuer", "title"):
        yield name, getattr(r, name)
    for f in r.fields:
        yield f.name, f
    for n, e in enumerate(r.events, 1):
        for name in EVENT_FIELDS:
            yield f"event{n}.{name}", getattr(e, name)


def build(paths):
    """-> {"documents": [...], "conflicts": [...]}; every file is compared with every other."""
    results, seen = [], set()
    for p in paths:
        r = _read(p)
        r.source_name = Path(p).name
        if r.doc_id and r.doc_id in seen:
            continue
        seen.add(r.doc_id)
        results.append(r)
    shared = cross_conflicts([r for r in results if r.supported])
    docs = []
    for r in results:
        a = assess_with_context(r, [o for o in results if o.supported and o is not r])
        own = attempt_conflicts(r)
        mine = [c for c in shared if any(v["source_name"] == r.source_name for v in c["values"])]
        for c in a.conflicts:                                 # corrigendum conflicts found by the ledger
            if not any(m["field"] == c["field"] and m["subject"] == c["subject"] for m in mine):
                c = {**c, "explanation": f"{c['field']} differs for {c['subject']}: " + " vs ".join(
                    f"{v['value']} ({v['source_name']})" for v in c["values"])}
                mine.append(c)
        failed = [x for x in a.rules if x.status == "fail"]
        critical = any(x.severity == "critical" for x in failed)
        values = dict(_values(r)) if r.supported else {}
        absent = ["total"] if r.doc_type == "fee" and "total" not in values else []
        negative = [k for k, x in values.items() if r.doc_type == "fee" and x.evidence and x.value
                    and k not in ("ref_no", "issue_date", "issuer", "title") and NEGATIVE.search(x.evidence.snippet)]
        late = any(x.rule_id == "R05" and x.event_id in {e.event_id for e in r.events if e.activity == "DEADLINE"}
                   for x in failed)
        critical = critical or bool(negative) or late
        status = "NOT_RUN" if not r.supported else "FAILED" if critical or absent else "PASSED"
        decision = a.decision
        if (mine or own or status == "FAILED") and decision == "AUTO_ACCEPT":
            decision = "REVIEW"
        data = {k: x.value for k, x in values.items()}
        conf = {k: x.confidence for k, x in values.items()}
        why = {k: x.confidence_reason for k, x in values.items()}
        for k in absent:
            data[k], conf[k], why[k] = None, None, "required value is blank or not found"
        docs.append({
            "source_name": r.source_name, "error": r.unsupported_reason, "doc_type": r.doc_type,
            "fields": data, "confidence": conf, "confidence_reason": why,
            "validation": {"status": status, "failed_rules": [x.rule_id for x in failed] + ["required_fields_present"] * bool(absent)
                           + ["amount_non_negative"] * bool(negative),
                           "messages": [f"{x.rule_id}: {x.message}" for x in failed] + [f"{k} is missing" for k in absent]
                           + [f"{k} is negative in the source text" for k in negative]},
            "conflicts": mine + own,
            "evidence": {k: {"source_text": x.evidence.snippet, "page": x.evidence.page}
                         for k, x in values.items() if x.evidence},
            "decision": decision, "reasons": a.reasons, "warnings": r.warnings})
    every = {c["explanation"]: c for d in docs for c in d["conflicts"] if c["kind"] != "cross_attempt"}
    return {"documents": docs, "conflicts": list(every.values())}
