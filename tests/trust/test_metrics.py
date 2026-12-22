import pytest

from bench import metrics as M
from perception.fields import detect_activity
from trust.matcher import AMBIGUOUS, MATCH

from .factories import aud, claim, doc, event, missing

REF1, REF2 = "SVNIT/Acad/EndSem/214/2026-27", "SVNIT/Acad/EndSem/231/2026-27"
HEADER = {"ref_no": REF1, "issue_date": "2026-10-26", "issuer": "Dean (Academic)", "academic_year": "2026-2027",
          "title": "End Semester Examination Time Table, Odd Semester 2026-27"}
AUD = {"programme": "BTECH", "year": 2, "semester": 3, "branches": ["ALL"]}


def exp(code="CS201", **kw):
    e = {"event": f"{code}-BTECH2", "course_code": code, "date": "2026-11-25", "weekday_printed": "WED",
         "start": "10:00", "end": "13:00", "venue": "LH-101"}
    e.update(kw)
    return e


def label(fname="n.pdf", events=None, claims=None, relations=None, header=None, **per):
    return {"case_id": "T", "documents": [fname], "audience": AUD, "header": header or HEADER,
            "fields": {fname: events if events is not None else [exp()]}, "relations": relations or [],
            "per_doc": {fname: {"header": header or HEADER, "audience": AUD, "claims": claims or [], **per}}}


# ------------------------------------------------------------------ values
@pytest.mark.parametrize("f, e, g, ok", [
    ("venue", "LH-101", "lh-101", True), ("venue", "LH-101", "LH-102", False), ("venue", "LH-101", None, False),
    ("venue", None, "anything", True), ("venue", M.ABSENT, None, True), ("venue", M.ABSENT, "LH-101", False),
    ("title", "End Semester Examination Time Table", "End Semester Examination Time Table, Odd Semester", True),
    ("title", "End Semester", "NOTICE", False), ("date", "2026-11-25", " 2026-11-25 ", True),
])
def test_values_equal(f, e, g, ok):
    assert M.values_equal(f, e, g) is ok


def test_classify_separates_missing_from_incorrect():
    assert M.classify("venue", "LH-101", None) == "missing"
    assert M.classify("venue", "LH-101", "") == "missing"
    assert M.classify("venue", "LH-101", "LH-102") == "incorrect"
    assert M.classify("venue", "LH-101", "LH-101") == "correct"


# ------------------------------------------------------------------ association
def test_events_pair_by_course_code_not_by_row_order():
    pred = [event("p:E1", code="MA201"), event("p:E2", code="CS201")]
    pairs, extra = M.associate_events([exp("CS201"), exp("MA201")], pred)
    assert [p.event_id for _, p in pairs] == ["p:E2", "p:E1"] and extra == []


def test_same_course_twice_prefers_the_row_with_the_same_date():
    pred = [event("p:E1", day="2026-11-26"), event("p:E2", day="2026-11-25")]
    (_, p), = M.associate_events([exp()], pred)[0]
    assert p.event_id == "p:E2"


def test_one_wrong_code_falls_back_to_the_date_of_an_unnamed_row():
    pred = [event("p:E1", code=None)]
    (_, p), = M.associate_events([exp()], pred)[0]
    assert p is not None


def test_unfound_event_is_none_and_surplus_rows_are_extra():
    pairs, extra = M.associate_events([exp("CS201")], [event("p:E1", code="EC203")])
    assert pairs[0][1] is None and len(extra) == 1


def test_deadlines_pair_by_activity():
    d = event("p:E1", code=None, activity="DEADLINE", day="2026-11-05")
    (_, p), = M.associate_events([{"event": "fee", "activity": "DEADLINE", "date": "2026-11-05"}], [d])[0]
    assert p is d


def test_claims_of_the_same_kind_are_not_confused():
    pred = [claim("p:C1", field="venue", old="LH-101", new="LH-204", course="CS201"),
            claim("p:C2", field="date", old="2026-11-25", new="2026-11-27", course="MA201", kind="CORRECTS")]
    expected = [{"kind": "CORRECTS", "field": "date", "old_value": "2026-11-25", "new_value": "2026-11-27", "event": "MA201"},
                {"kind": "CORRECTS", "field": "venue", "old_value": "LH-101", "new_value": "LH-204", "event": "CS201"}]
    pairs, extra = M.associate_claims(expected, pred)
    assert [p.claim_id for _, p in pairs] == ["p:C2", "p:C1"] and extra == []


def test_claim_with_one_agreeing_attribute_is_not_paired():
    pairs, extra = M.associate_claims([{"kind": "CORRECTS", "field": "venue"}], [claim(kind="SUPERSEDES", field="date")])
    assert pairs[0][1] is None and len(extra) == 1


# ------------------------------------------------------------------ scoring one document
def test_missing_and_wrong_are_counted_apart_and_never_skipped():
    res = doc(events=[event("p:E1", venue="LH-102", start=None)])
    score, _, _ = M.score_extraction(res, label(), "n.pdf")
    by = {(r.group, r.field): r.outcome for r in score.rows}
    assert by[("event", "venue")] == "incorrect" and by[("event", "start")] == "missing" and by[("event", "end")] == "correct"
    s = M.summarize_rows([score])
    assert s["event"]["missing"] == 1 and s["event"]["incorrect"] == 1 and s["event"]["total"] == 6


def test_unextracted_event_makes_every_field_missing():
    res = doc(events=[])
    score, _, _ = M.score_extraction(res, label(), "n.pdf")
    assert [r.outcome for r in score.rows if r.group == "event"] == ["missing"] * 6


def test_extra_events_and_claims_are_counted():
    res = doc(events=[event("p:E1"), event("p:E2", code="EC203")], claims=[claim()])
    score, _, _ = M.score_extraction(res, label(), "n.pdf")
    assert score.extra_events == 1 and score.extra_claims == 1


def test_label_none_is_not_scored_and_absent_is_scored():
    lab = label(events=[exp(venue=None, weekday_printed=M.ABSENT)])
    score, _, _ = M.score_extraction(doc(events=[event(wd="WED")]), lab, "n.pdf")
    assert all(r.field != "venue" for r in score.scored())
    assert next(r for r in score.scored() if r.field == "weekday_printed").outcome == "incorrect"


def test_unsupported_expectation():
    lab = label(supported=False)
    assert M.score_extraction(doc(supported=False), lab, "n.pdf")[0].supported_ok is True
    assert M.score_extraction(doc(), lab, "n.pdf")[0].supported_ok is False


def test_wrong_critical_ignores_weekday_but_not_venue():
    ok_but_weekday = M.score_extraction(doc(events=[event(wd="MON")]), label(), "n.pdf")[0]
    assert not ok_but_weekday.wrong_critical()
    assert M.score_extraction(doc(events=[event(venue="X-1")]), label(), "n.pdf")[0].wrong_critical()


def test_per_field_accuracy_keys():
    s = M.score_extraction(doc(), label(), "n.pdf")[0]
    assert M.per_field_accuracy([s])["event.venue"] == {"correct": 1, "total": 1}


# ------------------------------------------------------------------ matching accuracy over a pool
def pool_of(*items):
    out = {}
    for res, lab, fname in items:
        out[fname] = M.build_doc_eval(res, lab, fname, detect_activity)
    return out


def test_event_matching_counts_correct_abstained_and_wrong():
    a = doc("a", events=[event("a:E1")])
    b = doc("b", ref=REF2, events=[event("b:E1", audience=aud(branches=()))])          # branches unreadable
    pool = pool_of((a, label("a.pdf"), "a.pdf"), (b, label("b.pdf"), "b.pdf"))
    r = M.event_matching(pool)
    assert r["pairs"] == 1 and r["correct"] == 0 and r["abstained"] == 1 and r["wrong"] == 0


def test_event_matching_correct_when_identity_is_read():
    pool = pool_of((doc("a"), label("a.pdf"), "a.pdf"), (doc("b", events=[event("b:E1")]), label("b.pdf"), "b.pdf"))
    assert M.event_matching(pool)["correct"] == 1


def test_event_matching_unextracted_event_is_counted_separately():
    pool = pool_of((doc("a"), label("a.pdf"), "a.pdf"), (doc("b", events=[]), label("b.pdf"), "b.pdf"))
    assert M.event_matching(pool)["not_extracted"] == 1


def test_event_matching_ignores_pairs_with_different_codes():
    pool = pool_of((doc("a"), label("a.pdf"), "a.pdf"),
                   (doc("b", events=[event("b:E1", code="EC203")]), label("b.pdf", events=[exp("EC203")]), "b.pdf"))
    assert M.event_matching(pool)["pairs"] == 0


CLAIM_EXP = {"kind": "CORRECTS", "target_ref": REF1, "field": "venue", "old_value": "LH-101", "new_value": "LH-204", "event": "CS201"}


def claim_pool(pred_claim_kwargs=None, with_relation=True):
    base = doc("a", events=[event("a:E1")])
    corr = doc("b", ref=REF2, events=[], claims=[claim("b:C1", **(pred_claim_kwargs or {}))])
    rel = [{"new": "b.pdf", "old": "a.pdf", "kind": "CORRECTS"}] if with_relation else []
    lab_a = label("a.pdf")
    lab_b = label("b.pdf", events=[], claims=[CLAIM_EXP], relations=rel, header={**HEADER, "ref_no": REF2})
    return pool_of((base, lab_a, "a.pdf"), (corr, lab_b, "b.pdf"))


def test_claim_is_anchored_to_the_right_event():
    r = M.claim_matching(claim_pool())
    assert (r["claims"], r["correct"]) == (1, 1)


def test_claim_without_reference_is_an_abstention_not_a_hit():
    r = M.claim_matching(claim_pool({"target_ref": None}))
    assert r["abstained"] == 1 and r["correct"] == 0


def test_claim_pointing_at_another_notice_is_wrong():
    r = M.claim_matching(claim_pool({"target_ref": "SVNIT/Acad/EndSem/999/2026-27"}))
    assert r["wrong"] == 1


def test_relation_falls_back_to_the_cited_reference_when_the_label_lists_none():
    pool = claim_pool(with_relation=False)
    d = pool["b.pdf"]
    assert M.find_relation(pool, d, CLAIM_EXP)["old"] == "a.pdf"
    assert M.claim_matching(pool)["correct"] == 1
    assert M.find_relation(pool, d, {**CLAIM_EXP, "target_ref": "SVNIT/none/1/2026-27"}) is None
