"""The truth ledger: what is currently true for each event, recomputed from ALL claims and accepted edges.

Nothing here depends on upload order, and "latest issue date wins" is never used. A change claim has no effect
until an accepted edge (new supersedes old) says so; until then it only CONTESTS the value it disagrees with.

P2 scope: resolve() and build_ledger(). The certificate that decides whether an edge may exist (C1-C7) and the
human review that can add one are P3; here edges are simply an input.

States: CONFIRMED (one live value) | CONTESTED (competing values, a cycle, or an identity conflict) |
        CANCELLED (the only live statement is a cancellation) | UNKNOWN (no value at all).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from itertools import combinations
from typing import Iterable, Mapping, Optional, Sequence

from contracts.schemas import ChangeClaim, Event, ExtractionResult
from trust.matcher import AMBIGUOUS, MATCH, claim_course, field_value, match_claim, match_events, norm_ref

CONFIRMED, CONTESTED, CANCELLED, UNKNOWN = "CONFIRMED", "CONTESTED", "CANCELLED", "UNKNOWN"
CANCELLED_MARK = "CANCELLED"
FIELDS = ("date", "start", "end", "venue")
VALUE_KINDS = {"CORRECTS", "SUPERSEDES", "EXTENDS"}


@dataclass(frozen=True)
class Edge:
    """`new_id` supersedes `old_id`. source: 'certificate' (a passed check) or 'human' (a reviewer's decision)."""
    new_id: str
    old_id: str
    source: str = "certificate"


@dataclass(frozen=True)
class Resolution:
    state: str
    value: Optional[str]
    live: tuple = ()
    dead: tuple = ()
    notes: tuple = ()
    human_decided: bool = False

    def as_dict(self) -> dict:
        return {"state": self.state, "value": self.value, "live": list(self.live), "dead": list(self.dead),
                "notes": list(self.notes), "human_decided": self.human_decided}


def _edge(e) -> Edge:
    return e if isinstance(e, Edge) else Edge(*e) if isinstance(e, (tuple, list)) else Edge(**e)


def _has_cycle(edges: Sequence[Edge]) -> bool:
    graph: dict = {}
    for e in edges:
        graph.setdefault(e.new_id, set()).add(e.old_id)
    state: dict = {}

    def visit(n) -> bool:
        state[n] = 1
        for m in sorted(graph.get(n, ())):
            if state.get(m) == 1 or (m not in state and visit(m)):
                return True
        state[n] = 2
        return False

    return any(n not in state and visit(n) for n in sorted(graph))


def resolve(claims: Mapping[str, Optional[str]], edges: Iterable = ()) -> Resolution:
    """claims: {claim_id: value}; edges: accepted (new_id, old_id) pairs. Returns the resolved state.

    Duplicates collapse (the same value from two notices is one value). Two different live values, or a cycle of
    supersessions, give CONTESTED. Edges that mention unknown ids, or point at themselves, are ignored and noted.
    Input order never matters."""
    values = {cid: v.strip() for cid, v in claims.items() if v is not None and str(v).strip()}
    if not values:
        return Resolution(UNKNOWN, None)
    notes, usable = [], []
    for e in sorted({_edge(x) for x in edges}, key=lambda x: (x.new_id, x.old_id, x.source)):
        if e.new_id == e.old_id:
            if e.new_id in values:
                notes.append(f"ignored self-edge on {e.new_id}")
        elif e.new_id in values and e.old_id in values:
            usable.append(e)
        elif e.new_id in values or e.old_id in values:
            notes.append(f"ignored edge {e.new_id} -> {e.old_id}: the other end is not part of this value")
    dead = {e.old_id for e in usable}
    live = sorted(cid for cid in values if cid not in dead)
    human = any(e.source == "human" and e.new_id in live for e in usable)
    if _has_cycle(usable):
        return Resolution(CONTESTED, None, tuple(live), tuple(sorted(dead)),
                          tuple(notes + ["supersession edges form a cycle"]), human)
    distinct = {values[cid] for cid in live}
    if len(distinct) != 1:
        return Resolution(CONTESTED, None, tuple(live), tuple(sorted(dead)), tuple(notes), human)
    value = distinct.pop()
    if value == CANCELLED_MARK:
        return Resolution(CANCELLED, None, tuple(live), tuple(sorted(dead)), tuple(notes), human)
    return Resolution(CONFIRMED, value, tuple(live), tuple(sorted(dead)), tuple(notes), human)


# ---------------------------------------------------------------------------------------------- ledger
@dataclass
class Subject:
    subject_id: str
    event_ids: tuple
    doc_ids: tuple
    claim_ids: tuple = ()
    fields: dict = field(default_factory=dict)      # field -> Resolution
    identity_conflict: bool = False

    @property
    def state(self) -> str:
        states = [r.state for r in self.fields.values()]
        if self.identity_conflict or CONTESTED in states:
            return CONTESTED
        if CANCELLED in states:
            return CANCELLED
        return CONFIRMED if CONFIRMED in states else UNKNOWN

    def current(self) -> dict:
        return {f: r.value for f, r in self.fields.items() if r.state == CONFIRMED}


@dataclass
class Ledger:
    subjects: dict = field(default_factory=dict)             # subject_id -> Subject
    event_subject: dict = field(default_factory=dict)        # event_id -> subject_id
    claim_subject: dict = field(default_factory=dict)        # claim_id -> subject_id (attached claims only)
    ambiguous_events: list = field(default_factory=list)     # (event_id, event_id, reasons)
    ambiguous_claims: dict = field(default_factory=dict)     # claim_id -> [candidate event_ids]
    orphan_claims: list = field(default_factory=list)        # claim_ids with no known target
    unusable_claims: dict = field(default_factory=dict)      # claim_id -> reason
    dangling_edges: list = field(default_factory=list)       # Edge with an unknown id

    def states(self) -> dict:
        return {sid: s.state for sid, s in sorted(self.subjects.items())}

    def snapshot(self) -> dict:
        """A plain, order-independent description, used to compare two ledgers."""
        return {
            "subjects": {sid: {"events": list(s.event_ids), "claims": list(s.claim_ids), "state": s.state,
                               "fields": {f: r.as_dict() for f, r in sorted(s.fields.items())}}
                         for sid, s in sorted(self.subjects.items())},
            "ambiguous_events": sorted((a, b, list(r)) for a, b, r in self.ambiguous_events),
            "ambiguous_claims": {k: sorted(v) for k, v in sorted(self.ambiguous_claims.items())},
            "orphan_claims": sorted(self.orphan_claims),
            "unusable_claims": dict(sorted(self.unusable_claims.items())),
            "dangling_edges": sorted((e.new_id, e.old_id) for e in self.dangling_edges),
        }


class _Groups:
    def __init__(self, ids):
        self.parent = {i: i for i in ids}

    def find(self, x):
        while self.parent[x] != x:
            self.parent[x] = self.parent[self.parent[x]]
            x = self.parent[x]
        return x

    def union(self, a, b):
        ra, rb = self.find(a), self.find(b)
        if ra != rb:
            self.parent[max(ra, rb)] = min(ra, rb)


def _norm_value(f: str, v: Optional[str]) -> Optional[str]:
    return v.strip().upper() if v and f == "venue" else (v.strip() if v else None)


def build_ledger(docs: Sequence[ExtractionResult], edges: Iterable = ()) -> Ledger:
    """Recompute the whole ledger from every held notice and every accepted edge."""
    by_id = {}
    for d in docs:
        if d.supported:
            by_id.setdefault(d.doc_id, d)                 # the same file twice is one notice
    docs_sorted = [by_id[k] for k in sorted(by_id)]
    held = [(d, e) for d in docs_sorted for e in sorted(d.events, key=lambda e: e.event_id)]
    ev_doc = {e.event_id: d for d, e in held}
    ev_obj = {e.event_id: e for _, e in held}
    led = Ledger()

    # 1. group events that are the same real-world event
    groups = _Groups(ev_doc)
    for (da, ea), (db, eb) in combinations(held, 2):
        v = match_events(ea, eb, da.academic_year, db.academic_year)
        if v.verdict == MATCH:
            groups.union(ea.event_id, eb.event_id)
        elif v.verdict == AMBIGUOUS:
            led.ambiguous_events.append((ea.event_id, eb.event_id, v.reasons))
    members: dict = {}
    for eid in sorted(ev_doc):
        members.setdefault(groups.find(eid), []).append(eid)
    for eids in members.values():
        sid = "S:" + eids[0]
        conflict = any(match_events(ev_obj[a], ev_obj[b], ev_doc[a].academic_year, ev_doc[b].academic_year).verdict != MATCH
                       for a, b in combinations(eids, 2))
        led.subjects[sid] = Subject(sid, tuple(eids), tuple(sorted({ev_doc[i].doc_id for i in eids})),
                                    identity_conflict=conflict)
        for i in eids:
            led.event_subject[i] = sid

    # 2. attach each change claim to exactly one subject, or record why it could not be attached
    claims = {c.claim_id: (d, c) for d in docs_sorted for c in sorted(d.claims, key=lambda c: c.claim_id)}
    pending = []
    for cid in sorted(claims):
        _, c = claims[cid]
        if c.kind == "REFERENCES":
            continue
        matched, uncertain = set(), set()
        for d, e in held:
            verdict = match_claim(c, e, d).verdict
            if verdict == MATCH:
                matched.add(led.event_subject[e.event_id])
            elif verdict == AMBIGUOUS:
                uncertain.add(e.event_id)
        uncertain = {i for i in uncertain if led.event_subject[i] not in matched}
        if len(matched) == 1 and not uncertain:
            led.claim_subject[cid] = next(iter(matched))
        elif matched or uncertain:
            led.ambiguous_claims[cid] = sorted(
                {e for s in matched for e in led.subjects[s].event_ids} | uncertain)
        else:
            pending.append(cid)
    # a claim may correct a notice that itself only holds claims (A corrected by B, B corrected by C):
    # it joins the subject of the earlier claim it points at, once that claim is attached
    progress = True
    while pending and progress:
        progress = False
        for cid in list(pending):
            _, c = claims[cid]
            tr, code = norm_ref(c.target_ref), claim_course(c)
            targets = {led.claim_subject[oid] for oid, (od, o) in claims.items()
                       if oid != cid and oid in led.claim_subject and tr and code
                       and norm_ref(field_value(od.ref_no)) == tr and claim_course(o) == code}
            if len(targets) == 1:
                led.claim_subject[cid] = next(iter(targets))
                pending.remove(cid)
                progress = True
    led.orphan_claims.extend(pending)
    for sid in led.subjects:
        led.subjects[sid].claim_ids = tuple(sorted(c for c, s in led.claim_subject.items() if s == sid))

    # 3. which edges mention things we know about
    known = set(ev_doc) | set(claims)
    clean_edges = []
    for e in sorted({_edge(x) for x in edges}, key=lambda x: (x.new_id, x.old_id, x.source)):
        if e.new_id in known and e.old_id in known:
            clean_edges.append(e)
        else:
            led.dangling_edges.append(e)

    # 4. resolve every field of every subject
    for sid, subj in led.subjects.items():
        attached = [claims[c][1] for c in subj.claim_ids]
        for f in FIELDS:
            values: dict = {}
            for eid in subj.event_ids:
                values[eid] = _norm_value(f, field_value(getattr(ev_obj[eid], f)))
            for c in attached:
                if c.kind == "CANCELS":
                    values[c.claim_id] = CANCELLED_MARK
                elif c.kind in VALUE_KINDS and c.field == f and c.new_value:
                    values[c.claim_id] = _norm_value(f, c.new_value)
            applicable = [e for e in clean_edges if e.new_id in values]
            subj.fields[f] = resolve(values, applicable)
        for c in attached:
            if c.kind in VALUE_KINDS and (c.field not in FIELDS or not c.new_value):
                led.unusable_claims[c.claim_id] = "claim names no usable field or new value"
    return led
