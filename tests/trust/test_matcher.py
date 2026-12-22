import pytest

from trust.matcher import (AMBIGUOUS, DIFFERENT, MATCH, EventKey, audience_relation, claim_course, compare,
                           event_key, match_claim, match_events, norm_academic_year)

from .factories import P, aud, claim, doc, event, missing

AY = P("2026-2027")


def m(a, b, ay_a=AY, ay_b=AY):
    return match_events(a, b, ay_a, ay_b).verdict


def test_same_identity_matches_even_when_date_time_venue_differ():
    a = event("a:E1")
    b = event("b:E1", day="2026-12-01", wd="TUE", start="14:00", end="17:00", venue="CA-30")
    assert m(a, b) == MATCH


def test_key_has_no_date_time_or_venue_field():
    assert not {"date", "start", "end", "venue", "course_name"} & set(EventKey.__dataclass_fields__)


@pytest.mark.parametrize("change", [
    {"code": "EC203"},
    {"activity": "MAKEUP"},
    {"audience": aud(programme="MSC")},
    {"audience": aud(year=3)},
    {"audience": aud(semester=4)},
    {"audience": aud(branches=("ECE",)), "_vs": aud(branches=("CSE",))},
])
def test_contradicting_identity_is_different(change):
    base_aud = change.pop("_vs", None)
    a = event("a:E1", audience=base_aud) if base_aud else event("a:E1")
    assert m(a, event("b:E1", **change)) == DIFFERENT


def test_different_academic_year_is_different():
    assert m(event(), event("b:E1"), AY, P("2025-2026")) == DIFFERENT


def test_academic_year_formats_are_equivalent():
    assert norm_academic_year("2026-27") == norm_academic_year("2026-2027") == "2026"
    assert m(event(), event("b:E1"), P("2026-27"), AY) == MATCH


def test_different_branches_with_identical_titles_never_match():
    cse = event("a:E1", code="CS201", name="Data Structures", audience=aud(branches=("CSE",)))
    ece = event("b:E1", code="EC203", name="Data Structures", audience=aud(branches=("ECE",)))
    assert m(cse, ece) == DIFFERENT


def test_same_course_code_other_branch_is_different():
    assert m(event(audience=aud(branches=("CSE",))), event("b:E1", audience=aud(branches=("ECE",)))) == DIFFERENT


def test_similar_title_without_course_code_is_ambiguous_not_match():
    a, b = event("a:E1", code=None, name="Data Structures"), event("b:E1", code=None, name="Data Structure")
    assert m(a, b) == AMBIGUOUS


def test_same_title_one_code_missing_is_ambiguous():
    assert m(event("a:E1"), event("b:E1", code=None)) == AMBIGUOUS


@pytest.mark.parametrize("missing_part", [
    {"audience": aud(branches=())},
    {"audience": aud(year=None, semester=None)},
    {"audience": aud(programme=None)},
])
def test_missing_identity_part_is_ambiguous(missing_part):
    assert m(event("a:E1"), event("b:E1", **missing_part)) == AMBIGUOUS


def test_missing_academic_year_is_ambiguous():
    assert m(event(), event("b:E1"), AY, missing()) == AMBIGUOUS


def test_unknown_activity_is_ambiguous():
    assert m(event(activity="OTHER"), event("b:E1")) == AMBIGUOUS


def test_all_branches_is_compatible_with_one_branch():
    assert m(event(audience=aud(branches=("ALL",))), event("b:E1", audience=aud(branches=("CSE",)))) == MATCH


def test_partial_branch_overlap_is_ambiguous():
    a = event(audience=aud(branches=("CSE", "ECE")))
    b = event("b:E1", audience=aud(branches=("ECE", "ME")))
    assert m(a, b) == AMBIGUOUS


def test_contradiction_beats_missing():
    assert m(event(), event("b:E1", code="EC203", audience=aud(branches=()))) == DIFFERENT


def test_year_only_vs_semester_only_cannot_be_compared():
    a, b = event(audience=aud(semester=None)), event("b:E1", audience=aud(year=None))
    assert m(a, b) == AMBIGUOUS


def test_course_code_spacing_and_case_are_normalised():
    assert m(event(code="cs 201"), event("b:E1", code="CS-201")) == MATCH


def test_reasons_explain_the_verdict():
    r = compare(event_key(event(), AY), event_key(event("b:E1", code="EC203"), AY))
    assert r.verdict == DIFFERENT and "course code" in r.reasons[0]


def test_missing_state_field_is_not_a_value():
    a = event(course_code=missing())
    assert event_key(a).course_code is None


@pytest.mark.parametrize("a, b, expected", [
    (aud(), aud(branches=("CSE",)), "overlap"),
    (aud(branches=("CSE",)), aud(branches=("ECE",)), "disjoint"),
    (aud(programme="MSC"), aud(), "disjoint"),
    (aud(year=1), aud(year=2), "disjoint"),
    (aud(branches=()), aud(), "unknown"),
    (aud(programme=None), aud(), "unknown"),
])
def test_audience_relation(a, b, expected):
    assert audience_relation(a, b) == expected


# ---- claims against held events
HELD = doc("d1", events=[event("d1:E1")])


def test_claim_with_matching_reference_and_course_matches():
    assert match_claim(claim(), HELD.events[0], HELD).verdict == MATCH


def test_claim_course_comes_from_event_id():
    assert claim_course(claim()) == "CS201" and claim_course(claim(course=None)) is None


def test_claim_citing_other_reference_is_different():
    assert match_claim(claim(target_ref="SVNIT/Acad/EndSem/999/2026-27"), HELD.events[0], HELD).verdict == DIFFERENT


def test_claim_for_other_course_is_different():
    assert match_claim(claim(course="EC203"), HELD.events[0], HELD).verdict == DIFFERENT


def test_claim_without_reference_is_never_anchored():
    r = match_claim(claim(target_ref=None), HELD.events[0], HELD)
    assert r.verdict == AMBIGUOUS and "no reference" in r.reasons[0]


def test_claim_without_course_is_ambiguous():
    assert match_claim(claim(course=None), HELD.events[0], HELD).verdict == AMBIGUOUS

def test_reference_only_claim_matches_non_course_deadline():
    ref = "SVNIT/Acad/Fee/102/2026-27"
    held = doc(
        "d1",
        ref=ref,
        issue="2026-10-28",
        events=[
            event(
                "d1:E1",
                code=None,
                name=None,
                day="2026-11-05",
                activity="DEADLINE",
            )
        ],
    )
    c = claim(
        "d2:C1",
        kind="EXTENDS",
        target_ref=ref,
        target_date="2026-10-28",
        field="date",
        old="2026-11-05",
        new="2026-11-12",
        course=None,
    )

    assert match_claim(c, held.events[0], held).verdict == MATCH

def test_reference_only_claim_with_multiple_deadlines_is_ambiguous():
    ref = "SVNIT/Acad/Fee/102/2026-27"
    held = doc(
        "d1",
        ref=ref,
        issue="2026-10-28",
        events=[
            event("d1:E1", code=None, name=None,
                  day="2026-11-05", activity="DEADLINE"),
            event("d1:E2", code=None, name=None,
                  day="2026-11-10", activity="DEADLINE"),
        ],
    )
    c = claim(
        "d2:C1",
        kind="EXTENDS",
        target_ref=ref,
        target_date="2026-10-28",
        field="date",
        old="2026-11-05",
        new="2026-11-12",
        course=None,
    )

    assert match_claim(c, held.events[0], held).verdict == AMBIGUOUS
def test_reference_only_claim_is_ambiguous_with_mixed_deadlines():
    ref = "SVNIT/Acad/Fee/102/2026-27"
    held = doc(
        "d1",
        ref=ref,
        issue="2026-10-28",
        events=[
            event("d1:E1", code=None, name=None,
                  day="2026-11-05", activity="DEADLINE"),
            event("d1:E2", code="CS201",
                  day="2026-11-10", activity="DEADLINE"),
        ],
    )
    c = claim(
        "d2:C1",
        kind="EXTENDS",
        target_ref=ref,
        target_date="2026-10-28",
        field="date",
        old="2026-11-05",
        new="2026-11-12",
        course=None,
    )

    assert match_claim(c, held.events[0], held).verdict == AMBIGUOUS
def test_held_notice_without_reference_is_ambiguous():
    d = doc("d1", ref=None)
    assert match_claim(claim(), d.events[0], d).verdict == AMBIGUOUS


def test_claim_target_date_disagreeing_with_issue_date_is_ambiguous():
    assert match_claim(claim(target_date="2026-10-01"), HELD.events[0], HELD).verdict == AMBIGUOUS


def test_claim_naming_event_id_matches():
    c = claim(target_ref=None)
    c = c.model_copy(update={"event_id": "d1:E1"})
    assert match_claim(c, HELD.events[0], HELD).verdict == MATCH
