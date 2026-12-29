from itertools import permutations

import pytest

from trust.ledger import (CANCELLED, CONFIRMED, CONTESTED, UNKNOWN, Edge, build_ledger, resolve)

from .factories import aud, claim, doc, event


# ---------------------------------------------------------------- resolve()
def test_no_claims_is_unknown():
    assert resolve({}, []).state == UNKNOWN
    assert resolve({"a": None, "b": "  "}, []).state == UNKNOWN


def test_single_value_is_confirmed():
    r = resolve({"a": "LH-101"}, [])
    assert (r.state, r.value) == (CONFIRMED, "LH-101")


def test_duplicate_values_collapse_to_one():
    assert resolve({"a": "LH-101", "b": "LH-101", "c": "LH-101"}, []).state == CONFIRMED


def test_two_values_without_edge_are_contested_and_latest_is_not_assumed():
    r = resolve({"old": "LH-101", "new": "LH-204"}, [])
    assert r.state == CONTESTED and r.value is None and r.live == ("new", "old")


def test_accepted_edge_supersedes():
    r = resolve({"old": "LH-101", "new": "LH-204"}, [("new", "old")])
    assert (r.state, r.value, r.dead) == (CONFIRMED, "LH-204", ("old",))


def test_edge_direction_matters():
    assert resolve({"old": "LH-101", "new": "LH-204"}, [("old", "new")]).value == "LH-101"


def test_chain_a_b_c_resolves_to_the_end():
    r = resolve({"a": "1", "b": "2", "c": "3"}, [("b", "a"), ("c", "b")])
    assert (r.state, r.value) == (CONFIRMED, "3")


def test_cycle_is_contested_not_a_crash():
    r = resolve({"a": "1", "b": "2"}, [("a", "b"), ("b", "a")])
    assert r.state == CONTESTED and "cycle" in r.notes[-1]


def test_three_cycle_and_unrelated_value_still_contested():
    r = resolve({"a": "1", "b": "2", "c": "3", "d": "4"}, [("a", "b"), ("b", "c"), ("c", "a")])
    assert r.state == CONTESTED


def test_cancellation_only_is_cancelled():
    assert resolve({"c": "CANCELLED"}, []).state == CANCELLED


def test_cancellation_versus_value_is_contested_until_edge_accepted():
    assert resolve({"base": "LH-101", "cancel": "CANCELLED"}, []).state == CONTESTED
    assert resolve({"base": "LH-101", "cancel": "CANCELLED"}, [("cancel", "base")]).state == CANCELLED


def test_cancel_then_reinstated():
    r = resolve({"base": "1", "cancel": "CANCELLED", "again": "2"}, [("cancel", "base"), ("again", "cancel")])
    assert (r.state, r.value) == (CONFIRMED, "2")


def test_self_edge_is_ignored_and_noted():
    r = resolve({"a": "1"}, [("a", "a")])
    assert r.state == CONFIRMED and "self-edge" in r.notes[0]


def test_edge_to_unknown_id_is_ignored_and_noted():
    r = resolve({"a": "1", "b": "2"}, [("ghost", "a")])
    assert r.state == CONTESTED and "ghost" in r.notes[0]


def test_human_decision_is_kept_apart_from_source_claims():
    r = resolve({"a": "1", "b": "2", "human": "2"}, [Edge("human", "a", "human"), Edge("human", "b", "human")])
    assert r.state == CONFIRMED and r.human_decided is True
    assert resolve({"a": "1", "b": "2"}, [Edge("b", "a")]).human_decided is False


def test_duplicate_edges_do_not_change_the_result():
    once = resolve({"a": "1", "b": "2"}, [("b", "a")])
    twice = resolve({"a": "1", "b": "2"}, [("b", "a"), ("b", "a"), Edge("b", "a")])
    assert once.state == twice.state and once.value == twice.value


CLAIM_SETS = [
    ({"a": "1", "b": "2", "c": "3"}, [("b", "a"), ("c", "b")]),
    ({"a": "1", "b": "2", "c": "3"}, [("b", "a")]),
    ({"a": "1", "b": "2", "c": "3", "d": "CANCELLED"}, [("b", "a"), ("d", "c")]),
    ({"a": "1", "b": "1", "c": "2"}, [("c", "a"), ("c", "b")]),
    ({"a": "1", "b": "2"}, [("a", "b"), ("b", "a")]),
]


@pytest.mark.parametrize("claims, edges", CLAIM_SETS)
def test_every_order_of_claims_and_edges_gives_one_result(claims, edges):
    seen = set()
    for ck in permutations(claims):
        for ek in permutations(edges):
            r = resolve({k: claims[k] for k in ck}, list(ek))
            seen.add((r.state, r.value, r.live, r.dead))
    assert len(seen) == 1


# ---------------------------------------------------------------- build_ledger()
BASE = doc("d1", events=[event("d1:E1", code="CS201"), event("d1:E2", code="MA201", venue="LH-102")])
CORR = doc("d2", ref="SVNIT/Acad/EndSem/231/2026-27", issue="2026-11-02", events=[], claims=[claim("d2:C1")])


def led(docs, edges=()):
    return build_ledger(docs, edges)


def venue(ledger, event_id):
    return ledger.subjects[ledger.event_subject[event_id]].fields["venue"]


def test_single_notice_confirms_every_field():
    L = led([BASE])
    s = L.subjects[L.event_subject["d1:E1"]]
    assert s.state == CONFIRMED and s.current() == {"date": "2026-11-25", "start": "10:00", "end": "13:00", "venue": "LH-101"}


def test_same_file_twice_is_one_notice():
    assert led([BASE, BASE]).snapshot() == led([BASE]).snapshot()


def test_same_event_in_two_notices_is_one_subject():
    other = doc("d9", ref="SVNIT/Acad/EndSem/300/2026-27", events=[event("d9:E1", code="CS201")])
    L = led([BASE, other])
    assert L.event_subject["d1:E1"] == L.event_subject["d9:E1"]
    assert venue(L, "d1:E1").state == CONFIRMED                       # identical value twice is still one value


def test_conflicting_notices_without_proof_are_contested_whatever_their_dates():
    later = doc("d9", ref="SVNIT/Acad/EndSem/300/2026-27", issue="2026-12-30",
                events=[event("d9:E1", code="CS201", venue="LH-305")])
    for docs in ([BASE, later], [later, BASE]):
        assert venue(led(docs), "d1:E1").state == CONTESTED


def test_corrigendum_without_certificate_only_contests():
    L = led([BASE, CORR])
    assert L.claim_subject["d2:C1"] == L.event_subject["d1:E1"]
    assert venue(L, "d1:E1").state == CONTESTED


def test_corrigendum_with_accepted_edge_supersedes():
    L = led([BASE, CORR], [Edge("d2:C1", "d1:E1")])
    r = venue(L, "d1:E1")
    assert (r.state, r.value) == (CONFIRMED, "LH-204")
    other_field = L.subjects[L.event_subject["d1:E1"]].fields["date"]
    assert other_field.value == "2026-11-25"                           # an edge from a venue claim never touches the date


def test_other_courses_are_untouched():
    assert venue(led([BASE, CORR]), "d1:E2").state == CONFIRMED


def test_corrigendum_for_unknown_reference_is_orphan_not_confirmed():
    L = led([CORR])
    assert L.orphan_claims == ["d2:C1"] and not L.subjects


def test_corrigendum_without_reference_is_ambiguous_not_attached():
    c = doc("d3", ref="SVNIT/Acad/EndSem/232/2026-27", events=[], claims=[claim("d3:C1", target_ref=None)])
    L = led([BASE, c])
    assert "d3:C1" in L.ambiguous_claims and "d3:C1" not in L.claim_subject
    assert venue(L, "d1:E1").state == CONFIRMED

def test_reference_only_extension_attaches_to_unique_deadline_event():
    ref = "SVNIT/Acad/Fee/102/2026-27"

    held = doc(
        "fee1",
        ref=ref,
        issue="2026-10-28",
        events=[
            event(
                "fee1:E1",
                code=None,
                name=None,
                day="2026-11-05",
                activity="DEADLINE",
            )
        ],
    )

    extension = doc(
        "fee2",
        ref="SVNIT/Acad/Fee/103/2026-27",
        issue="2026-11-04",
        events=[],
        claims=[
            claim(
                "fee2:C1",
                kind="EXTENDS",
                target_ref=ref,
                target_date="2026-10-28",
                field="date",
                old="2026-11-05",
                new="2026-11-12",
                course=None,
            )
        ],
    )

    L = led([held, extension])

    assert L.claim_subject["fee2:C1"] == L.event_subject["fee1:E1"]
    assert "fee2:C1" not in L.ambiguous_claims
    assert "fee2:C1" not in L.orphan_claims

def test_claim_matching_two_subjects_is_ambiguous():
    twin = doc("d1", events=[event("d1:E1", code="CS201", audience=aud(branches=("CSE",))),
                             event("d1:E2", code="CS201", audience=aud(branches=("ECE",)))])
    L = led([twin, CORR])
    assert "d2:C1" in L.ambiguous_claims and not L.claim_subject


def test_cancellation_claim_is_contested_then_cancelled_with_edge():
    cancel = doc("d4", ref="SVNIT/Acad/EndSem/240/2026-27", events=[],
                 claims=[claim("d4:C1", kind="CANCELS", field="date", old="2026-11-25", new=None)])
    L = led([BASE, cancel])
    assert L.subjects[L.event_subject["d1:E1"]].state == CONTESTED
    L2 = led([BASE, cancel], [Edge("d4:C1", "d1:E1", "human")])
    s = L2.subjects[L2.event_subject["d1:E1"]]
    assert s.state == CANCELLED and s.fields["date"].human_decided


def test_references_claim_changes_nothing():
    ref = doc("d5", ref="SVNIT/Acad/EndSem/241/2026-27", events=[],
              claims=[claim("d5:C1", kind="REFERENCES", field=None, old=None, new=None)])
    L = led([BASE, ref])
    assert not L.claim_subject and not L.orphan_claims and not L.ambiguous_claims


def test_claim_without_field_is_unusable():
    bad = doc("d6", ref="SVNIT/Acad/EndSem/242/2026-27", events=[], claims=[claim("d6:C1", field=None, old=None, new=None)])
    assert "d6:C1" in led([BASE, bad]).unusable_claims


def test_dangling_edge_is_reported_and_harmless():
    L = led([BASE], [Edge("ghost:C1", "d1:E1")])
    assert [(e.new_id, e.old_id) for e in L.dangling_edges] == [("ghost:C1", "d1:E1")]
    assert venue(L, "d1:E1").state == CONFIRMED


def test_unsupported_documents_are_ignored():
    assert led([doc("u", supported=False)]).subjects == {}


def test_different_branches_with_similar_titles_stay_separate_subjects():
    a = doc("a", events=[event("a:E1", code="CS201", name="Data Structures", audience=aud(branches=("CSE",)))])
    b = doc("b", ref="SVNIT/Acad/EndSem/219/2026-27",
            events=[event("b:E1", code="EC203", name="Data Structures", audience=aud(branches=("ECE",)), venue="LH-204")])
    L = led([a, b])
    assert L.event_subject["a:E1"] != L.event_subject["b:E1"]
    assert all(s.state == CONFIRMED for s in L.subjects.values())


def test_ambiguous_identity_is_not_merged_and_is_reported():
    a = doc("a", events=[event("a:E1", code="CS201")])
    b = doc("b", ref="SVNIT/Acad/EndSem/300/2026-27", events=[event("b:E1", code="CS201", audience=aud(branches=()))])
    L = led([a, b])
    assert L.event_subject["a:E1"] != L.event_subject["b:E1"] and len(L.ambiguous_events) == 1


def test_non_transitive_identity_is_flagged_as_conflict():
    # ALL matches CSE and ECE, but CSE and ECE are different
    a = doc("a", events=[event("a:E1", code="CS201", audience=aud(branches=("ALL",)))])
    b = doc("b", ref="SVNIT/Acad/EndSem/300/2026-27", events=[event("b:E1", code="CS201", audience=aud(branches=("CSE",)))])
    c = doc("c", ref="SVNIT/Acad/EndSem/301/2026-27", events=[event("c:E1", code="CS201", audience=aud(branches=("ECE",)))])
    L = led([a, b, c])
    assert any(s.identity_conflict and s.state == CONTESTED for s in L.subjects.values())


# ---------------------------------------------------------------- order independence
SCENARIOS = {
    "timetable + corrigendum": ([BASE, CORR], [Edge("d2:C1", "d1:E1")]),
    "timetable + corrigendum, no edge": ([BASE, CORR], []),
    "two corrigenda chain": ([BASE, CORR, doc("d7", ref="SVNIT/Acad/EndSem/250/2026-27", issue="2026-11-10", events=[],
                                              claims=[claim("d7:C1", target_ref="SVNIT/Acad/EndSem/231/2026-27",
                                                            target_date="2026-11-02", old="LH-204", new="LH-305")])],
                              [Edge("d2:C1", "d1:E1"), Edge("d7:C1", "d2:C1")]),
    "conflicting timetables": ([BASE, doc("d9", ref="SVNIT/Acad/EndSem/300/2026-27",
                                          events=[event("d9:E1", code="CS201", venue="LH-305")])], []),
    "orphan + base": ([BASE, doc("d8", ref="SVNIT/Acad/EndSem/260/2026-27", events=[],
                                 claims=[claim("d8:C1", target_ref="SVNIT/Acad/EndSem/999/2026-27")])], []),
}


@pytest.mark.parametrize("name", SCENARIOS)
def test_every_upload_order_and_edge_order_gives_the_same_ledger(name):
    docs, edges = SCENARIOS[name]
    reference = build_ledger(docs, edges).snapshot()
    for dperm in permutations(docs):
        for eperm in permutations(edges):
            assert build_ledger(list(dperm), list(eperm)).snapshot() == reference


def test_two_corrigenda_chain_resolves_to_the_last_value():
    docs, edges = SCENARIOS["two corrigenda chain"]
    r = venue(build_ledger(docs, edges), "d1:E1")
    assert (r.state, r.value) == (CONFIRMED, "LH-305")


def test_chain_edge_to_a_replaced_claim_does_not_revive_older_values():
    docs, edges = SCENARIOS["two corrigenda chain"]
    r = venue(build_ledger(docs, edges[:1]), "d1:E1")                # only the first edge accepted
    assert r.state == CONTESTED                                         # the second corrigendum is still unproven
