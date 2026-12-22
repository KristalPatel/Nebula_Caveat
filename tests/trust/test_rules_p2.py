import copy

import pytest

from trust.rules import canonical_content, run_rules

from .factories import aud, claim, doc, event, missing


def one(results, rule_id, event_id=None):
    got = [r for r in results if r.rule_id == rule_id and (event_id is None or r.event_id == event_id)]
    assert got, f"{rule_id} not produced"
    return got[0]


def status(data, rule_id, event_id=None, others=None):
    return one(run_rules(data, others), rule_id, event_id).status


TWO = [event("d:E1", code="CS201"), event("d:E2", code="MA201")]


# ---- R10 audience clash
def test_r10_pass_when_exams_do_not_overlap():
    evs = [event("d:E1", code="CS201", start="10:00", end="13:00"),
           event("d:E2", code="MA201", start="14:00", end="17:00")]
    assert status(doc(events=evs), "R10", "d:E1") == "pass"


def test_r10_fail_when_same_audience_overlaps_in_time():
    evs = [event("d:E1", code="CS201", start="10:00", end="13:00", venue="LH-101"),
           event("d:E2", code="MA201", start="12:00", end="15:00", venue="LH-102")]
    r = one(run_rules(doc(events=evs)), "R10", "d:E2")
    assert r.status == "fail" and r.severity == "critical" and "CS201" in r.message


def test_r10_different_branches_may_overlap():
    evs = [event("d:E1", code="CS201", audience=aud(branches=("CSE",))),
           event("d:E2", code="EC203", audience=aud(branches=("ECE",)), venue="LH-102")]
    assert status(doc(events=evs), "R10", "d:E1") == "pass"


def test_r10_different_days_do_not_clash():
    evs = [event("d:E1", code="CS201"), event("d:E2", code="MA201", day="2026-11-26", wd="THU")]
    assert status(doc(events=evs), "R10", "d:E1") == "pass"


def test_r10_not_run_for_single_event_or_unknown_times():
    assert status(doc(), "R10") == "not_run"
    evs = [event("d:E1", code="CS201", start=None), event("d:E2", code="MA201")]
    assert status(doc(events=evs), "R10", "d:E2") == "not_run"


def test_r10_same_course_twice_is_not_a_clash():
    evs = [event("d:E1", code="CS201"), event("d:E2", code="CS201")]
    assert status(doc(events=evs), "R10", "d:E1") == "not_run"


def test_r10_unknown_audience_is_not_called_a_clash():
    evs = [event("d:E1", code="CS201", audience=aud(branches=())), event("d:E2", code="MA201")]
    assert status(doc(events=evs), "R10", "d:E1") == "not_run"


# ---- R11 venue clash
def test_r11_fail_same_room_same_time_different_courses():
    evs = [event("d:E1", code="CS201", audience=aud(branches=("CSE",))),
           event("d:E2", code="EC203", audience=aud(branches=("ECE",)))]
    r = one(run_rules(doc(events=evs)), "R11", "d:E1")
    assert r.status == "fail" and r.severity == "warning"


def test_r11_pass_different_rooms():
    evs = [event("d:E1", code="CS201"), event("d:E2", code="MA201", venue="LH-102")]
    assert status(doc(events=evs), "R11", "d:E1") == "pass"


def test_r11_pass_same_room_different_time():
    evs = [event("d:E1", code="CS201"), event("d:E2", code="MA201", start="14:00", end="17:00")]
    assert status(doc(events=evs), "R11", "d:E1") == "pass"


def test_r11_not_run_single_event_or_venue_missing():
    assert status(doc(), "R11") == "not_run"
    evs = [event("d:E1", code="CS201", venue=None), event("d:E2", code="MA201")]
    assert status(doc(events=evs), "R11", "d:E1") == "not_run"


# ---- R12 claim has target and new value
def test_r12_pass():
    assert status(doc(events=[], claims=[claim()]), "R12") == "pass"


def test_r12_fail_without_target():
    assert status(doc(events=[], claims=[claim(target_ref=None, target_date=None)]), "R12") == "fail"


def test_r12_fail_without_new_value():
    r = one(run_rules(doc(events=[], claims=[claim(new=None)])), "R12")
    assert r.status == "fail" and r.severity == "critical" and "new value" in r.message


def test_r12_cancel_needs_no_new_value():
    assert status(doc(events=[], claims=[claim(kind="CANCELS", new=None, field="date", old="2026-11-25")]), "R12") == "pass"


def test_r12_not_run_for_reference_only_claim():
    assert status(doc(events=[], claims=[claim(kind="REFERENCES", field=None, old=None, new=None)]), "R12") == "not_run"


# ---- R13 new value differs from old
def test_r13_pass_fail_not_run():
    assert status(doc(events=[], claims=[claim()]), "R13") == "pass"
    assert status(doc(events=[], claims=[claim(new="lh-101")]), "R13") == "fail"
    assert status(doc(events=[], claims=[claim(old=None)]), "R13") == "not_run"


def test_r13_is_a_warning():
    assert one(run_rules(doc(events=[], claims=[claim(new="LH-101")])), "R13").severity == "warning"


def test_claim_rules_run_once_per_claim():
    d = doc(events=[], claims=[claim("d:C1"), claim("d:C2", new="LH-305")])
    assert len([r for r in run_rules(d) if r.rule_id == "R12"]) == 2


# ---- R14 same reference, different content
def other(doc_id="x", **kw):
    return doc(doc_id, **kw)


def test_r14_not_run_without_other_notices_or_reference():
    assert status(doc(), "R14") == "not_run"
    assert status(doc(ref=None), "R14", others=[other()]) == "not_run"


def test_r14_not_run_when_other_notices_have_other_references():
    assert status(doc(), "R14", others=[other(ref="SVNIT/Acad/EndSem/999/2026-27")]) == "not_run"


def test_r14_pass_same_reference_same_content_even_if_file_differs():
    a = doc("d1", events=[event("d1:E1")])
    b = doc("d2", events=[event("d2:E1")])
    assert canonical_content(a) == canonical_content(b)
    assert status(a, "R14", others=[b]) == "pass"


def test_r14_fail_same_reference_different_content():
    a = doc("d1", events=[event("d1:E1")])
    b = doc("d2", events=[event("d2:E1", venue="LH-305")])
    r = one(run_rules(a, others=[b]), "R14")
    assert r.status == "fail" and r.severity == "critical" and "d2"[:2] in r.message


def test_r14_ignores_itself_and_unsupported_documents():
    a = doc("d1")
    assert status(a, "R14", others=[a]) == "not_run"
    assert status(a, "R14", others=[doc("u", supported=False)]) == "not_run"


def test_r14_reference_comparison_ignores_spacing_and_case():
    a = doc("d1")
    b = doc("d2", ref="svnit/acad/endsem/214/2026-27", events=[event("d2:E1", venue="LH-305")])
    assert status(a, "R14", others=[b]) == "fail"


def test_r14_skips_invalid_stored_documents():
    assert status(doc(), "R14", others=[{"doc_id": "broken"}]) == "not_run"


def test_r14_not_run_for_unsupported_document():
    assert status(doc(supported=False), "R14", others=[doc("x")]) == "not_run"


# ---- independence from OCR confidence
@pytest.mark.parametrize("conf", [0.0, 0.3, 0.99])
def test_no_rule_result_depends_on_confidence(conf):
    base_evs = [event("d:E1", code="CS201", conf=0.98), event("d:E2", code="MA201", start="12:00", end="15:00", conf=0.98)]
    low_evs = [event("d:E1", code="CS201", conf=conf), event("d:E2", code="MA201", start="12:00", end="15:00", conf=conf)]
    claims = [claim()]
    a = [(r.rule_id, r.status, r.message) for r in run_rules(doc(events=base_evs, claims=claims))]
    b = [(r.rule_id, r.status, r.message) for r in run_rules(doc(events=low_evs, claims=claims))]
    assert a == b


def test_new_rules_do_not_run_when_schema_is_invalid():
    assert [r.rule_id for r in run_rules({"doc_id": "x"})] == ["R01"]


def test_all_fourteen_rules_are_produced_for_a_full_notice():
    d = doc(events=TWO, claims=[claim()])
    assert {r.rule_id for r in run_rules(d, others=[other()])} == {f"R{i:02d}" for i in range(1, 15)}


def test_run_rules_accepts_dicts_and_does_not_mutate_input():
    raw = doc(events=TWO).model_dump()
    snapshot = copy.deepcopy(raw)
    run_rules(raw)
    assert raw == snapshot
def test_r11_different_known_rooms_pass_even_when_times_unknown():
    evs = [
        event("d:E1", venue="LH-101", start=None, end=None),
        event("d:E2", code="MA201", venue="LH-102", start=None, end=None),
    ]
    assert status(doc(events=evs), "R11", "d:E1") == "pass"


def test_r14_canonical_content_handles_missing_optional_values():
    d = doc("missing-values", events=[
        event("missing-values:E1", code=None),
        event("missing-values:E2", code="CS201"),
    ])
    assert canonical_content(d)


def test_r14_ignores_document_local_claim_event_ids():
    a = doc("a", claims=[
        claim().model_copy(update={"event_id": "a:E1"})
    ])
    b = doc("b", claims=[
        claim().model_copy(update={"event_id": "b:E1"})
    ])
    assert canonical_content(a) == canonical_content(b)


def test_r14_preserves_course_reference_in_claim_content():
    a = doc("a", claims=[
        claim().model_copy(update={"event_id": "course:CS201"})
    ])
    b = doc("b", claims=[
        claim().model_copy(update={"event_id": "course:MA201"})
    ])
    assert canonical_content(a) != canonical_content(b)