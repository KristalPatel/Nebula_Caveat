"""Event matching: are two records the same real-world event?

Identity key: course code (or activity) + programme + year/semester + branches + exam type + academic year.
Date, time and venue are NOT part of the key, because they are exactly what a change notice alters.
Course titles are never used, so similar titles alone can never produce MATCH.

Verdicts:
  DIFFERENT  any known identity part contradicts
  AMBIGUOUS  nothing contradicts, but identity cannot be established (missing part, partial overlap)
  MATCH      every identity part is known on both sides and compatible
Never reads OCR confidence.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Literal, Optional

from contracts.schemas import Audience, ChangeClaim, Event, ExtractionResult, Extracted

MATCH = "MATCH"
AMBIGUOUS = "AMBIGUOUS"
DIFFERENT = "DIFFERENT"
UNKNOWN_ACTIVITY = {"OTHER", "UNKNOWN", ""}


@dataclass(frozen=True)
class EventKey:
    course_code: Optional[str]
    activity: Optional[str]
    programme: Optional[str]
    year: Optional[int]
    semester: Optional[int]
    branches: frozenset
    academic_year: Optional[str]


@dataclass(frozen=True)
class MatchResult:
    verdict: str
    reasons: tuple

    def as_dict(self) -> dict:
        return {"verdict": self.verdict, "reasons": list(self.reasons)}


def field_value(f: Optional[Extracted]) -> Optional[str]:
    """The value only if it was actually read."""
    if f is None or f.state.value != "present" or not f.value:
        return None
    return f.value


def norm_code(text: Optional[str]) -> Optional[str]:
    if not text:
        return None
    out = re.sub(r"[\s\-]", "", text).upper()
    return out or None


def norm_ref(text: Optional[str]) -> Optional[str]:
    if not text:
        return None
    out = re.sub(r"\s+", "", text).upper()
    return out or None


def norm_academic_year(text: Optional[str]) -> Optional[str]:
    """'2026-2027' and '2026-27' both become '2026'."""
    m = re.search(r"\d{4}", text or "")
    return m.group(0) if m else None


def event_key(event: Event, academic_year: Optional[Extracted] = None) -> EventKey:
    act = (event.activity or "").strip().upper()
    a = event.audience
    return EventKey(
        course_code=norm_code(field_value(event.course_code)),
        activity=None if act in UNKNOWN_ACTIVITY else act,
        programme=(a.programme or "").strip().upper() or None,
        year=a.year,
        semester=a.semester,
        branches=frozenset(b.strip().upper() for b in a.branches if b and b.strip()),
        academic_year=norm_academic_year(field_value(academic_year)))


def _branches(a: frozenset, b: frozenset):
    """-> 'same' | 'partial' | 'disjoint' | 'unknown'"""
    if not a or not b:
        return "unknown"
    if a == b or "ALL" in a or "ALL" in b:
        return "same"
    if a & b:
        return "partial"
    return "disjoint"


def compare(a: EventKey, b: EventKey) -> MatchResult:
    diffs, missing, partial = [], [], []

    def pair(name, x, y):
        if x is None or y is None:
            missing.append(name)
        elif x != y:
            diffs.append(f"{name} differs ({x} vs {y})")

    pair("course code", a.course_code, b.course_code)
    pair("exam type", a.activity, b.activity)
    pair("programme", a.programme, b.programme)
    pair("academic year", a.academic_year, b.academic_year)
    comparable_level = False
    for name, x, y in (("year", a.year, b.year), ("semester", a.semester, b.semester)):
        if x is not None and y is not None:
            comparable_level = True
            if x != y:
                diffs.append(f"{name} differs ({x} vs {y})")
    if not comparable_level:
        missing.append("year or semester")
    rel = _branches(a.branches, b.branches)
    if rel == "disjoint":
        diffs.append(f"branches differ ({sorted(a.branches)} vs {sorted(b.branches)})")
    elif rel == "partial":
        partial.append("branches overlap only partly")
    elif rel == "unknown":
        missing.append("branches")
    if diffs:
        return MatchResult(DIFFERENT, tuple(diffs))
    if missing or partial:
        return MatchResult(AMBIGUOUS, tuple([f"missing: {m}" for m in missing] + partial))
    return MatchResult(MATCH, ("all identity parts known and compatible",))


def match_events(a: Event, b: Event, ay_a: Optional[Extracted] = None,
                 ay_b: Optional[Extracted] = None) -> MatchResult:
    return compare(event_key(a, ay_a), event_key(b, ay_b))


def audience_relation(a: Audience, b: Audience) -> Literal["overlap", "disjoint", "unknown"]:
    """Do two audiences share students? Unknown parts never count as overlap."""
    prog_a, prog_b = (a.programme or "").upper(), (b.programme or "").upper()
    if prog_a and prog_b and prog_a != prog_b:
        return "disjoint"
    for x, y in ((a.year, b.year), (a.semester, b.semester)):
        if x is not None and y is not None and x != y:
            return "disjoint"
    ba = frozenset(s.strip().upper() for s in a.branches if s.strip())
    bb = frozenset(s.strip().upper() for s in b.branches if s.strip())
    rel = _branches(ba, bb)
    if rel == "disjoint":
        return "disjoint"
    level_known = any(x is not None and y is not None for x, y in ((a.year, b.year), (a.semester, b.semester)))
    if not (prog_a and prog_b) or not level_known or rel == "unknown":
        return "unknown"
    return "overlap"


def claim_course(claim: ChangeClaim) -> Optional[str]:
    """The perception layer carries the course as 'course:CODE' (documented contract gap)."""
    eid = claim.event_id or ""
    return norm_code(eid.split(":", 1)[1]) if eid.startswith("course:") else None


def match_claim(claim: ChangeClaim, event: Event, event_doc: ExtractionResult) -> MatchResult:
    """Does this change claim point at this held event?

    Course-specific claims require a matching course code.
    Reference-only claims may match one unique, non-course-specific
    deadline event in the cited notice.
    """
    if claim.event_id and not claim.event_id.startswith("course:") and claim.event_id == event.event_id:
        return MatchResult(MATCH, ("claim names this event id",))

    tr, dr = norm_ref(claim.target_ref), norm_ref(field_value(event_doc.ref_no))
    code, ecode = claim_course(claim), norm_code(field_value(event.course_code))

    if tr and dr and tr != dr:
        return MatchResult(DIFFERENT, ("claim cites another reference number",))
    if code and ecode and code != ecode:
        return MatchResult(DIFFERENT, (f"course code differs ({code} vs {ecode})",))
    if not tr:
        return MatchResult(AMBIGUOUS, ("claim cites no reference number, so its target is not established",))
    if not dr:
        return MatchResult(AMBIGUOUS, ("the held notice has no readable reference number",))

    issued = field_value(event_doc.issue_date)
    if claim.target_date is not None and issued and claim.target_date.isoformat() != issued:
        return MatchResult(AMBIGUOUS, ("stated notice date differs from the held notice's issue date",))

    if not code or not ecode:
        if (
            not code
            and not ecode
            and claim.field == "date"
            and event.activity == "DEADLINE"
        ):
            deadlines = [
                candidate for candidate in event_doc.events
                if candidate.activity == "DEADLINE"
            ]
            if (
                len(deadlines) == 1
                and deadlines[0].event_id == event.event_id
                and not norm_code(field_value(deadlines[0].course_code))
            ):
                return MatchResult(MATCH, ("reference and unique non-course deadline event match",))

        return MatchResult(AMBIGUOUS, ("course code missing, so the event cannot be identified",))

    return MatchResult(MATCH, ("reference number and course code both match",))