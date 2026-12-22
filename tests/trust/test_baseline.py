from trust.baseline import baseline_decision, baseline_resolve

from .factories import claim, doc, event


def rec(records, code, activity="END_SEM"):
    return records[(code, activity)]


def test_latest_issue_date_wins_regardless_of_input_order():
    old = doc("a", issue="2026-10-01", events=[event("a:E1", venue="LH-101")])
    new = doc("b", ref="SVNIT/Acad/EndSem/300/2026-27", issue="2026-11-01", events=[event("b:E1", venue="LH-305")])
    for docs in ([old, new], [new, old]):
        assert rec(baseline_resolve(docs), "CS201").values["venue"] == "LH-305"


def test_baseline_applies_the_newest_notice_even_when_it_is_unproven():
    base = doc("a", issue="2026-10-01")
    unproven = doc("b", ref=None, issue="2026-12-30", events=[], claims=[claim("b:C1", target_ref=None, new="LH-999")])
    assert rec(baseline_resolve([base, unproven]), "CS201").values["venue"] == "LH-999"


def test_baseline_applies_cancellation():
    base = doc("a")
    cancel = doc("b", issue="2026-11-02", events=[], claims=[claim("b:C1", kind="CANCELS", field="date", new=None)])
    assert rec(baseline_resolve([base, cancel]), "CS201").cancelled is True


def test_baseline_ignores_unsupported_documents_and_claims_without_a_course():
    base = doc("a")
    noise = doc("b", issue="2026-12-01", events=[], claims=[claim("b:C1", course=None, new="LH-999")])
    r = baseline_resolve([base, doc("u", supported=False), noise])
    assert rec(r, "CS201").values["venue"] == "LH-101"


def test_baseline_has_no_notion_of_course_audience():
    a = doc("a", issue="2026-10-01", events=[event("a:E1", venue="LH-101")])
    b = doc("b", ref="X/1", issue="2026-10-02", events=[event("b:E1", venue="LH-777")])
    assert len(baseline_resolve([a, b])) == 1             # same course code collapses; that is the baseline's weakness


def test_missing_issue_date_is_oldest_and_ties_are_deterministic():
    a = doc("a", issue=None, events=[event("a:E1", venue="LH-101")])
    b = doc("b", ref="X/1", issue="2026-10-02", events=[event("b:E1", venue="LH-777")])
    assert rec(baseline_resolve([b, a]), "CS201").values["venue"] == "LH-777"
    t1 = doc("c", issue="2026-10-02", events=[event("c:E1", venue="LH-1")])
    t2 = doc("d", ref="X/2", issue="2026-10-02", events=[event("d:E1", venue="LH-2")])
    assert baseline_resolve([t1, t2])[("CS201", "END_SEM")].values == baseline_resolve([t2, t1])[("CS201", "END_SEM")].values


def test_baseline_never_abstains():
    assert baseline_decision(doc()) == "AUTO_ACCEPT"
    assert baseline_decision(doc(supported=False)) == "REJECT"
    assert baseline_decision(doc(events=[])) == "REJECT"
