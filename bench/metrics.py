"""Scoring primitives for the official (B) evaluator. Pure functions: no files, no OCR.

Comparison rules are the same for every arm. A missing value and a wrong value are counted separately, both are
errors, and nothing is skipped silently. A label value of None means "not scored"; ABSENT means "the notice does not
state this, so the system must not invent it"."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional, Sequence

from rapidfuzz import fuzz

from contracts.helpers import present
from contracts.schemas import Audience, ChangeClaim, Event, Evidence, Extracted, ExtractionResult
from trust.matcher import (AMBIGUOUS, DIFFERENT, MATCH, claim_course, compare, event_key, field_value, match_claim,
                           match_events, norm_code, norm_ref)

ABSENT = "<absent>"
EVENT_FIELDS = ("course_code", "date", "weekday_printed", "start", "end", "venue")
CRITICAL_EVENT_FIELDS = ("course_code", "date", "start", "end", "venue")
HEADER_FIELDS = ("ref_no", "issue_date", "issuer", "academic_year", "title")
CLAIM_FIELDS = ("kind", "target_ref", "field", "old_value", "new_value", "event")
GROUPS = ("header", "event", "claim")
_EV = Evidence(page=1, bbox=(0, 0, 1, 1), snippet="label")


@dataclass(frozen=True)
class Row:
    doc: str
    group: str
    item: str
    field: str
    expected: Optional[str]
    got: Optional[str]
    outcome: str                 # correct | missing | incorrect


@dataclass
class DocScore:
    rows: list = field(default_factory=list)
    extra_events: int = 0
    extra_claims: int = 0
    supported_ok: Optional[bool] = None

    def scored(self):
        return [r for r in self.rows if r.expected is not None]

    def wrong_critical(self) -> bool:
        """Any wrong or missing critical event field, or any wrong claim field."""
        return any(r.outcome != "correct" for r in self.scored()
                   if (r.group == "event" and r.field in CRITICAL_EVENT_FIELDS) or r.group == "claim")


# ------------------------------------------------------------------------------------------ values
def _clean(v) -> Optional[str]:
    if v is None:
        return None
    s = str(v).strip()
    return s or None


def values_equal(field_name: str, expected, got) -> bool:
    e, g = _clean(expected), _clean(got)
    if e is None:
        return True                       # not scored
    if e == ABSENT:
        return g is None
    if g is None:
        return False
    if field_name in ("issuer", "title"):
        return fuzz.ratio(e.lower(), g.lower()) >= 85 or e.lower() in g.lower()
    return e.lower() == g.lower()


def classify(field_name: str, expected, got) -> str:
    g = _clean(got)
    if values_equal(field_name, expected, got):
        return "correct"
    return "missing" if g is None else "incorrect"


def _val(f: Optional[Extracted]) -> Optional[str]:
    return field_value(f)


# ------------------------------------------------------------------------------------------ association
def associate_events(expected: Sequence[dict], predicted: Sequence[Event]):
    """One-to-one pairing of labelled events with extracted ones. Identity comes from the course code
    (deadlines from the activity); date only breaks ties. -> (pairs [(expected, predicted|None)], unused predicted)"""
    used: set = set()
    pairs = []
    for exp in expected:
        pick = None
        code = norm_code(exp.get("course_code"))
        if exp.get("activity") == "DEADLINE":
            cands = [k for k, p in enumerate(predicted) if k not in used and p.activity == "DEADLINE"]
        elif code:
            cands = [k for k, p in enumerate(predicted) if k not in used and norm_code(_val(p.course_code)) == code]
        else:
            cands = []
        if cands:
            pick = next((k for k in cands if _val(predicted[k].date) == exp.get("date")), cands[0])
        else:       # one wrong code must not become a cascade of "missing": fall back to the date of an unnamed row
            pick = next((k for k, p in enumerate(predicted) if k not in used and _val(p.date) == exp.get("date")
                         and _val(p.course_code) is None), None)
        if pick is not None:
            used.add(pick)
        pairs.append((exp, predicted[pick] if pick is not None else None))
    return pairs, [p for k, p in enumerate(predicted) if k not in used]


def _claim_attrs(c: ChangeClaim) -> dict:
    return {"kind": c.kind, "target_ref": c.target_ref, "field": c.field, "old_value": c.old_value,
            "new_value": c.new_value, "event": claim_course(c)}


def associate_claims(expected: Sequence[dict], predicted: Sequence[ChangeClaim]):
    """Pair claims by how many attributes agree (never by kind alone, so several claims of one kind stay apart).
    A pair needs at least two agreeing attributes."""
    scored = []
    for i, exp in enumerate(expected):
        for j, c in enumerate(predicted):
            got = _claim_attrs(c)
            s = sum(1 for k in CLAIM_FIELDS if exp.get(k) is not None and values_equal(k, exp.get(k), got[k]))
            if s >= 2:
                scored.append((-s, i, j))
    taken_i, taken_j, chosen = set(), set(), {}
    for _, i, j in sorted(scored):
        if i not in taken_i and j not in taken_j:
            taken_i.add(i), taken_j.add(j)
            chosen[i] = j
    pairs = [(exp, predicted[chosen[i]] if i in chosen else None) for i, exp in enumerate(expected)]
    return pairs, [c for j, c in enumerate(predicted) if j not in taken_j]


# ------------------------------------------------------------------------------------------ one document
def doc_label_parts(label: dict, fname: str) -> dict:
    per = label.get("per_doc", {}).get(fname, {})
    single = len(label.get("documents", [])) == 1
    return {"header": per.get("header") or (label.get("header", {}) if single else {}),
            "audience": per.get("audience") or label.get("audience") or {},
            "claims": per.get("claims", []), "events": label.get("fields", {}).get(fname, []),
            "supported": per.get("supported", True), "tags": per.get("tags", label.get("tags", []))}


def score_extraction(result: ExtractionResult, label: dict, fname: str):
    """-> (DocScore, event pairs, claim pairs)"""
    parts = doc_label_parts(label, fname)
    score = DocScore()
    score.supported_ok = bool(result.supported) == bool(parts["supported"])
    if not parts["supported"]:
        return score, [], []
    for f in HEADER_FIELDS:
        exp, got = parts["header"].get(f), _val(getattr(result, f))
        score.rows.append(Row(fname, "header", f, f, _clean(exp), got, classify(f, exp, got)))
    pairs, extra = associate_events(parts["events"], result.events)
    for exp, pred in pairs:
        item = exp.get("event") or exp.get("course_code") or "event"
        for f in EVENT_FIELDS:
            if f not in exp:
                continue
            got = _val(getattr(pred, f)) if pred else None
            score.rows.append(Row(fname, "event", item, f, _clean(exp[f]), got, classify(f, exp[f], got)))
    score.extra_events = len(extra)
    cpairs, cextra = associate_claims(parts["claims"], result.claims)
    for i, (exp, pred) in enumerate(cpairs, 1):
        got_attrs = _claim_attrs(pred) if pred else {}
        for f in CLAIM_FIELDS:
            if exp.get(f) is None:
                continue
            got = got_attrs.get(f)
            score.rows.append(Row(fname, "claim", f"claim{i}", f, _clean(exp[f]), got, classify(f, exp[f], got)))
    score.extra_claims = len(cextra)
    return score, pairs, cpairs


def summarize_rows(scores: Sequence[DocScore]) -> dict:
    """Field-level exact match by group, with missing and incorrect counted apart."""
    out = {g: {"correct": 0, "missing": 0, "incorrect": 0, "total": 0} for g in GROUPS}
    for s in scores:
        for r in s.scored():
            out[r.group]["total"] += 1
            out[r.group][r.outcome] += 1
    tot = {k: sum(out[g][k] for g in GROUPS) for k in ("correct", "missing", "incorrect", "total")}
    out["all"] = {**tot, "accuracy": round(tot["correct"] / tot["total"], 4) if tot["total"] else None}
    for g in GROUPS:
        out[g]["accuracy"] = round(out[g]["correct"] / out[g]["total"], 4) if out[g]["total"] else None
    out["extra_events"] = sum(s.extra_events for s in scores)
    out["extra_claims"] = sum(s.extra_claims for s in scores)
    return out


def per_field_accuracy(scores: Sequence[DocScore]) -> dict:
    tot: dict = {}
    for s in scores:
        for r in s.scored():
            c = tot.setdefault(f"{r.group}.{r.field}", [0, 0])
            c[1] += 1
            c[0] += int(r.outcome == "correct")
    return {k: {"correct": v[0], "total": v[1]} for k, v in sorted(tot.items())}


# ------------------------------------------------------------------------------------------ gold objects
def gold_audience(d: dict) -> Audience:
    return Audience(programme=d.get("programme"), year=d.get("year"), semester=d.get("semester"),
                    branches=list(d.get("branches") or []))


def gold_event(exp: dict, audience: dict, activity: str, doc: str, n: int) -> Event:
    def f(v):
        return present(str(v), str(v), 1.0, "label", _EV) if v else Extracted(state="missing")
    return Event(event_id=f"gold:{doc}:{n}", activity=exp.get("activity") or activity,
                 course_code=f(exp.get("course_code")), course_name=Extracted(state="missing"),
                 audience=gold_audience(audience), date=f(exp.get("date")), weekday_printed=f(exp.get("weekday_printed")),
                 start=f(exp.get("start")), end=f(exp.get("end")), venue=f(exp.get("venue")))


def gold_academic_year(parts: dict) -> Extracted:
    v = parts["header"].get("academic_year")
    return present(v, v, 1.0, "label", _EV) if v else Extracted(state="missing")


# ------------------------------------------------------------------------------------------ matching accuracy
@dataclass
class DocEval:
    fname: str
    label: dict
    result: ExtractionResult
    score: DocScore
    event_pairs: list            # [(expected dict, predicted Event | None)]
    claim_pairs: list            # [(expected dict, predicted ChangeClaim | None)]
    gold_events: list = field(default_factory=list)     # Event objects built from the labels, same order as event_pairs
    gold_ay: Optional[Extracted] = None


def build_doc_eval(result, label, fname, activity_of) -> DocEval:
    score, pairs, cpairs = score_extraction(result, label, fname)
    parts = doc_label_parts(label, fname)
    gold = [gold_event(exp, parts["audience"], activity_of(parts["header"].get("title")), fname, n)
            for n, (exp, _) in enumerate(pairs, 1)]
    return DocEval(fname, label, result, score, pairs, cpairs, gold, gold_academic_year(parts))


def event_matching(pool: dict) -> dict:
    """For every pair of labelled events that share a course code (the only pairs where identity is in question):
    the verdict the matcher gives on the labelled events is the truth; the matcher's verdict on the extracted events
    must agree. An event that was not extracted counts as wrong."""
    items = [(d, g, pred) for d in pool.values() for g, (_, pred) in zip(d.gold_events, d.event_pairs)]
    total = correct = abstained = wrong = missed = 0
    rows = []
    for (da, ga, pa), (db, gb, pb) in _pairs(items):
        if norm_code(_val(ga.course_code)) != norm_code(_val(gb.course_code)) or not _val(ga.course_code):
            continue
        truth = compare(event_key(ga, da.gold_ay), event_key(gb, db.gold_ay)).verdict
        got = "NOT_EXTRACTED" if pa is None or pb is None else \
            match_events(pa, pb, da.result.academic_year, db.result.academic_year).verdict
        total += 1
        if got == "NOT_EXTRACTED":
            missed += 1
        elif truth == got:
            correct += 1
        elif got == AMBIGUOUS:
            abstained += 1          # the matcher declined to decide: safe, but not a correct verdict
        else:
            wrong += 1
        rows.append({"a": f"{da.fname}:{_val(ga.course_code)}", "b": f"{db.fname}:{_val(gb.course_code)}",
                     "expected": truth, "got": got})
    return {"pairs": total, "correct": correct, "abstained": abstained, "wrong": wrong, "not_extracted": missed,
            "accuracy": round(correct / total, 4) if total else None, "rows": rows}


def _pairs(items):
    for i in range(len(items)):
        for j in range(i + 1, len(items)):
            yield items[i], items[j]


def find_relation(pool: dict, d: "DocEval", cexp: dict) -> Optional[dict]:
    """The labelled relation a labelled claim belongs to. Uses the label's `relations`; if the label lists none, falls
    back to the labelled notice whose reference number the claim cites (never to a guess about dates or titles)."""
    rels = d.label.get("relations", [])
    hit = next((r for r in rels if r["new"] == d.fname and r.get("kind") == cexp.get("kind")),
               next((r for r in rels if r["new"] == d.fname), None))
    if hit:
        return hit
    ref = norm_ref(cexp.get("target_ref"))
    if ref:
        for o in pool.values():
            if o.fname != d.fname and norm_ref(doc_label_parts(o.label, o.fname)["header"].get("ref_no")) == ref:
                return {"new": d.fname, "old": o.fname, "kind": cexp.get("kind"), "derived": True}
    return None


def claim_matching(pool: dict) -> dict:
    """For every labelled change claim whose target notice is labelled: does the matcher anchor the extracted claim
    to the right extracted event? MATCH to the right event = correct, AMBIGUOUS = abstained (safe), anything else
    = wrong. A claim that was never extracted, or whose target was not read, is reported as not_extracted."""
    out = {"claims": 0, "correct": 0, "abstained": 0, "wrong": 0, "not_extracted": 0, "rows": []}
    for d in pool.values():
        for exp, pred in d.claim_pairs:
            rel = find_relation(pool, d, exp)
            target = pool.get(rel["old"]) if rel else None
            if not rel or target is None:
                continue
            gold_idx = [i for i, (e, _) in enumerate(target.event_pairs) if norm_code(e.get("course_code")) == norm_code(exp.get("event"))] \
                if exp.get("event") else ([0] if len(target.event_pairs) == 1 else [])
            out["claims"] += 1
            pred_event = target.event_pairs[gold_idx[0]][1] if len(gold_idx) == 1 else None
            if pred is None or pred_event is None:
                verdict = "NOT_EXTRACTED"
                out["not_extracted"] += 1
            else:
                verdict = match_claim(pred, pred_event, target.result).verdict
                out[{MATCH: "correct", AMBIGUOUS: "abstained", DIFFERENT: "wrong"}[verdict]] += 1
            out["rows"].append({"claim": f"{d.fname}:{exp.get('kind')}", "target": rel["old"], "verdict": verdict})
    n = out["claims"]
    out["accuracy"] = round(out["correct"] / n, 4) if n else None
    return out
