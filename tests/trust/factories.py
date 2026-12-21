"""Builders for contract objects used across the trust tests (no OCR, no files)."""
from datetime import date

from contracts.helpers import missing, present, unreadable
from contracts.schemas import Audience, ChangeClaim, Event, Evidence, Extracted, ExtractionResult

EV = Evidence(page=1, bbox=(0.1, 0.1, 0.9, 0.2), snippet="snippet")


def P(value, conf=0.98):
    return present(value, value, conf, "test", EV)


def _f(value, conf):
    """A string becomes a present field; None becomes missing; an Extracted is used as given."""
    if isinstance(value, Extracted):
        return value
    return P(value, conf) if value else missing()


def aud(programme="BTECH", year=2, semester=3, branches=("ALL",)):
    return Audience(programme=programme, year=year, semester=semester, branches=list(branches))


def event(eid="d1:E1", code="CS201", name="Data Structures", day="2026-11-25", wd="WED", start="10:00",
          end="13:00", venue="LH-101", audience=None, activity="END_SEM", conf=0.98, **over):
    f = dict(
        event_id=eid, activity=activity, course_code=_f(code, conf), course_name=_f(name, conf),
        audience=audience or aud(), date=_f(day, conf), weekday_printed=_f(wd, conf),
        start=_f(start, conf), end=_f(end, conf), venue=_f(venue, conf))
    f.update(over)
    return Event(**f)


def claim(cid="d2:C1", kind="CORRECTS", target_ref="SVNIT/Acad/EndSem/214/2026-27", target_date="2026-10-26",
          field="venue", old="LH-101", new="LH-204", course="CS201"):
    return ChangeClaim(claim_id=cid, kind=kind, target_ref=target_ref,
                       target_date=date.fromisoformat(target_date) if target_date else None, field=field,
                       old_value=old, new_value=new, event_id=f"course:{course}" if course else None, evidence=EV)


def doc(doc_id="d1", ref="SVNIT/Acad/EndSem/214/2026-27", issue="2026-10-26", issuer="Dean (Academic)",
        academic_year="2026-2027", events=None, claims=None, supported=True, **over):
    f = dict(doc_id=doc_id, source_name=f"{doc_id}.pdf", supported=supported,
             ref_no=P(ref) if ref else missing(), issue_date=P(issue) if issue else missing(),
             issuer=P(issuer) if issuer else missing(), title=P("End Semester Time Table"),
             academic_year=P(academic_year) if academic_year else missing(),
             events=events if events is not None else [event(f"{doc_id}:E1")], claims=claims or [],
             engine="native", seconds=0.1)
    if not supported:
        f.update(events=[], claims=[], unsupported_reason="not a notice")
    f.update(over)
    return ExtractionResult(**f)


__all__ = ["P", "aud", "event", "claim", "doc", "missing", "unreadable"]
