"""Writes the eight fixtures B builds against:  python -m contracts.make_fixtures
F1 clean timetable | F2 its explicit corrigendum | F3 same event, different venue, NO reference |
F4 weekday does not match the date | F5 different branch, similar title | F6 unsupported document |
F7 internship notice | F8 fee notice whose printed total is wrong."""
import json
from pathlib import Path
from datetime import date
from .schemas import (ExtractionResult, Event, Audience, ChangeClaim, Evidence, DocField)
from .helpers import present, missing

OUT = Path(__file__).parent / "fixtures"
SHA = lambda n: (f"{n:02d}" * 32)[:64]  # noqa: E731  fake but valid-looking 64-hex ids


def ev(snippet, page=1, bbox=(0.1, 0.4, 0.9, 0.45)):
    from .schemas import Evidence
    return Evidence(page=page, bbox=bbox, snippet=snippet)


def P(raw, value=None, c=0.98, why="native text 0.98; format ok; clean cell", snip=None):
    return present(raw, value or raw, c, why, ev(snip or raw))


def event(i, doc, code, name, d, wd, s, e, venue, aud, act="END_SEM", c=0.98):
    return Event(event_id=f"{doc[:8]}:E{i}", activity=act, course_code=P(code, c=c), course_name=P(name, c=c),
                 audience=aud, date=P(d[1], d[0], c), weekday_printed=P(wd[1], wd[0], c),
                 start=P(s[1], s[0], c), end=P(e[1], e[0], c), venue=P(venue, c=c))


def base(doc, name, ref, issue, issuer="Dean (Academic)", title="End Semester Examination Time Table, Odd Semester 2026-27", **kw):
    return dict(doc_id=doc, source_name=name, supported=True, language="en", script="Latin",
                ref_no=P(ref), issue_date=P(issue[1], issue[0]), issuer=P(issuer), title=P(title),
                academic_year=P("2026-27", "2026-2027"), quality={"text_layer": 1.0, "pages": 1.0},
                engine="native", seconds=0.1, **kw)


BT = Audience(programme="BTECH", year=2, semester=3, branches=["ALL"])
CSE = Audience(programme="BTECH", year=2, semester=3, branches=["CSE"])
ECE = Audience(programme="BTECH", year=2, semester=3, branches=["ECE"])


def build():
    d1, d2, d3, d4, d5 = SHA(1), SHA(2), SHA(3), SHA(4), SHA(5)
    f1 = ExtractionResult(**base(d1, "f1_timetable.pdf", "SVNIT/Acad/EndSem/214/2026-27", ("2026-10-26", "26.10.2026")), events=[
        event(1, d1, "CS201", "Data Structures", ("2026-11-25", "25.11.2026"), ("WED", "Wednesday"), ("10:00", "10:00 AM"), ("13:00", "01:00 PM"), "LH-101", BT),
        event(2, d1, "MA201", "Engineering Mathematics III", ("2026-11-23", "23.11.2026"), ("MON", "Monday"), ("10:00", "10:00 AM"), ("13:00", "01:00 PM"), "LH-101", BT)])
    f2 = ExtractionResult(**base(d2, "f2_corrigendum.pdf", "SVNIT/Acad/EndSem/231/2026-27", ("2026-11-02", "02.11.2026"),
                                 title="Corrigendum: End Semester Examination Time Table"), claims=[ChangeClaim(
        claim_id=f"{d2[:8]}:C1", kind="CORRECTS", target_ref="SVNIT/Acad/EndSem/214/2026-27", target_date=date(2026, 10, 26),
        field="venue", old_value="LH-101", new_value="LH-204", event_id="course:CS201",
        evidence=ev("the venue of CS201 on 25.11.2026 stands changed from LH-101 to LH-204", bbox=(0.1, 0.3, 0.9, 0.36)))])
    f3 = ExtractionResult(**base(d3, "f3_no_reference.pdf", "SVNIT/Acad/EndSem/236/2026-27", ("2026-11-04", "04.11.2026")), events=[
        event(1, d3, "CS201", "Data Structures", ("2026-11-25", "25.11.2026"), ("WED", "Wednesday"), ("10:00", "10:00 AM"), ("13:00", "01:00 PM"), "LH-305", BT)])
    f4 = ExtractionResult(**base(d4, "f4_weekday_mismatch.pdf", "SVNIT/Acad/EndSem/226/2026-27", ("2026-10-29", "29.10.2026")), events=[
        event(1, d4, "PH102", "Engineering Physics", ("2026-11-25", "25.11.2026"), ("TUE", "Tuesday"), ("10:00", "10:00 AM"), ("13:00", "01:00 PM"), "LH-101", BT)])
    f5 = ExtractionResult(**base(d5, "f5_other_branch.pdf", "SVNIT/Acad/EndSem/219/2026-27", ("2026-10-27", "27.10.2026")), events=[
        event(1, d5, "EC203", "Data Structures", ("2026-11-25", "25.11.2026"), ("WED", "Wednesday"), ("10:00", "10:00 AM"), ("13:00", "01:00 PM"), "LH-204", ECE)])
    m = missing("document not read")
    f6 = ExtractionResult(doc_id=SHA(6), source_name="f6_poster.png", supported=False,
                          unsupported_reason="This does not look like a notice or a receipt (for example a poster or a photo).",
                          ref_no=m, issue_date=m, issuer=m, title=m, academic_year=m, engine="none", seconds=0.2)
    def F(name, raw, value=None, snip=None):
        return DocField(name=name, **P(raw, value, snip=snip).model_dump())

    f7 = ExtractionResult(**base(SHA(7), "f7_internship.pdf", "SVNIT/TP/12/2026-27", ("2026-11-10", "10.11.2026"),
                                 issuer="Training and Placement Officer", title="Internship Opportunity"),
                          doc_type="internship", fields=[
        F("company", "Example Labs"), F("stipend", "Rs 20000", "20000", "Stipend: Rs 20000 per month"),
        F("apply_by", "20.12.2026", "2026-12-20", "Apply by 20.12.2026")])
    f8 = ExtractionResult(**base(SHA(8), "f8_fee_wrong_total.pdf", "SVNIT/Hostel/7/2026-27", ("2026-11-10", "10.11.2026"),
                                 issuer="Chief Warden", title="Hostel Fee Notice"),
                          doc_type="fee", fields=[
        F("tuition_fee", "8000"), F("lab_fee", "1000"), F("library_fee", "1000"),
        F("total", "9,500", "9500", "Total: 9,500")])
    return {"f1_clean_timetable": f1, "f2_explicit_corrigendum": f2, "f3_no_reference_venue_change": f3,
            "f4_weekday_mismatch": f4, "f5_other_branch_similar_title": f5, "f6_unsupported": f6,
            "f7_internship": f7, "f8_fee_wrong_total": f8}


if __name__ == "__main__":
    OUT.mkdir(exist_ok=True)
    for name, obj in build().items():
        (OUT / f"{name}.json").write_text(obj.model_dump_json(indent=2), encoding="utf-8")
    print("wrote", len(build()), "fixtures to", OUT)
