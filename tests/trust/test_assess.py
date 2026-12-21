from pathlib import Path

import pytest
from contracts.schemas import ExtractionResult

from store import db
from trust.assess import assess, assess_with_context, reason_code
from trust.ledger import Edge
from trust.policy import Policy

from .factories import aud, claim, doc, event, missing, unreadable

FIX = Path("contracts/fixtures")


def fixture(name):
    return ExtractionResult.model_validate_json((FIX / f"{name}.json").read_text(encoding="utf-8"))


def codes(a):
    return sorted({reason_code(r) for r in a.reasons})


# ------------------------------------------------------------------ the six frozen fixtures
def test_clean_timetable_is_auto_accepted():
    a = assess_with_context(fixture("f1_clean_timetable"))
    assert a.decision == "AUTO_ACCEPT" and codes(a) == ["ALL_CHECKS_PASSED"] and a.certificates == []


def test_unsupported_document_is_rejected_with_its_reason():
    a = assess_with_context(fixture("f6_unsupported"))
    assert a.decision == "REJECT" and codes(a) == ["UNSUPPORTED_DOCUMENT"]


def test_weekday_mismatch_goes_to_review_through_rule_r03():
    a = assess_with_context(fixture("f4_weekday_mismatch"))
    assert a.decision == "REVIEW" and any(r.startswith("CRITICAL_RULE_FAILED: R03") for r in a.reasons)


def test_corrigendum_alone_is_an_orphan_claim_and_goes_to_review():
    a = assess_with_context(fixture("f2_explicit_corrigendum"))
    assert a.decision == "REVIEW" and codes(a) == ["ORPHAN_CLAIM"]
    assert a.matches[0]["outcome"] == "orphan"


def test_corrigendum_with_its_target_is_contested_until_a_certificate_exists():
    a = assess_with_context(fixture("f2_explicit_corrigendum"), [fixture("f1_clean_timetable")])
    assert a.decision == "REVIEW" and codes(a) == ["CONTESTED"] and a.matches[0]["outcome"] == "attached"
    assert a.conflicts[0]["field"] == "venue" and a.certificates == []


def test_same_event_different_venue_without_reference_is_contested():
    a = assess_with_context(fixture("f3_no_reference_venue_change"), [fixture("f1_clean_timetable")])
    assert a.decision == "REVIEW" and "CONTESTED" in codes(a)


def test_other_branch_similar_title_does_not_disturb_the_clean_notice():
    a = assess_with_context(fixture("f5_other_branch_similar_title"), [fixture("f1_clean_timetable")])
    assert a.decision == "AUTO_ACCEPT"
    assert a.matches[0]["same_event_as"] == [] and a.matches[0]["ambiguous_with"] == []


# ------------------------------------------------------------------ fields and confidence
def test_low_confidence_critical_field_goes_to_review():
    a = assess_with_context(doc(events=[event(conf=0.80)]))
    assert a.decision == "REVIEW" and "LOW_CONFIDENCE" in codes(a)


def test_threshold_comes_from_the_policy_not_the_code():
    d = doc(events=[event(conf=0.80)])
    assert assess_with_context(d, policy=Policy(confidence_threshold=0.75)).decision == "AUTO_ACCEPT"
    assert assess_with_context(d, policy=Policy(confidence_threshold=0.95)).decision == "REVIEW"


def test_confidence_exactly_at_threshold_passes():
    assert assess_with_context(doc(events=[event(conf=0.85)])).decision == "AUTO_ACCEPT"


def test_present_field_with_unknown_confidence_is_not_trusted():
    e = event()
    e = e.model_copy(update={"venue": e.venue.model_copy(update={"confidence": None})})
    assert "LOW_CONFIDENCE" in codes(assess_with_context(doc(events=[e])))


@pytest.mark.parametrize("name", ["course_code", "date", "start", "end", "venue"])
def test_missing_critical_field_goes_to_review(name):
    a = assess_with_context(doc(events=[event(**{name: missing()})]))
    assert a.decision == "REVIEW" and "FIELD_MISSING" in codes(a)


def test_unreadable_critical_field_goes_to_review():
    a = assess_with_context(doc(events=[event(venue=unreadable("L#-1o1", "smudged"))]))
    assert a.decision == "REVIEW" and "FIELD_UNREADABLE" in codes(a)


@pytest.mark.parametrize("audience", [aud(branches=()), aud(programme=None), aud(year=None, semester=None)])
def test_incomplete_audience_goes_to_review(audience):
    a = assess_with_context(doc(events=[event(audience=audience)]))
    assert a.decision == "REVIEW" and "FIELD_MISSING" in codes(a)


def test_deadline_needs_only_date_and_audience():
    d = event(activity="DEADLINE", code=None, start=None, end=None, venue=None)
    assert assess_with_context(doc(events=[d])).decision == "AUTO_ACCEPT"
    assert assess_with_context(doc(events=[event(activity="DEADLINE", code=None, start=None, end=None, venue=None,
                                                 date=missing())])).decision == "REVIEW"


def test_missing_or_unlisted_issuer_goes_to_review():
    assert "ISSUER_MISSING" in codes(assess_with_context(doc(issuer=None)))
    p = Policy(known_issuers=("Dean (Academic)",))
    assert assess_with_context(doc(), policy=p).decision == "AUTO_ACCEPT"
    assert "ISSUER_UNKNOWN" in codes(assess_with_context(doc(issuer="Some Student Club"), policy=p))


# ------------------------------------------------------------------ rejection and invalid input
def test_notice_with_nothing_in_it_is_rejected():
    a = assess_with_context(doc(events=[]))
    assert a.decision == "REJECT" and codes(a) == ["NO_CONTENT"]


def test_invalid_output_is_rejected_with_r01():
    a = assess_with_context({"doc_id": "x"})
    assert a.decision == "REJECT" and codes(a) == ["SCHEMA_INVALID"] and a.rules[0].rule_id == "R01"
    assert assess_with_context({}).doc_id == ""


def test_critical_rule_failure_goes_to_review_but_warning_alone_does_not():
    bad_date = assess_with_context(doc(events=[event(day="2026-02-31")]))
    assert bad_date.decision == "REVIEW"
    only_warning = assess_with_context(doc(events=[event(code="X1")]))               # R07 is a warning
    assert only_warning.decision == "AUTO_ACCEPT" and "WARNING_RULE_FAILED" in codes(only_warning)


# ------------------------------------------------------------------ matching and ledger
def test_event_that_may_be_a_known_event_is_not_silently_accepted():
    held = doc("d0", ref="SVNIT/Acad/EndSem/100/2026-27", events=[event("d0:E1")])
    new = doc("d1", events=[event("d1:E1", audience=aud(branches=()))])
    a = assess_with_context(new, [held])
    assert a.decision == "REVIEW" and "AMBIGUOUS_EVENT_MATCH" in codes(a)


def test_claim_without_reference_is_ambiguous():
    held = doc("d0", ref="SVNIT/Acad/EndSem/100/2026-27")
    c = doc("d1", ref="SVNIT/Acad/EndSem/231/2026-27", events=[], claims=[claim("d1:C1", target_ref=None)])
    a = assess_with_context(c, [held])
    assert a.decision == "REVIEW" and "AMBIGUOUS_CLAIM_TARGET" in codes(a)


def test_claim_without_usable_field_is_unresolved():
    held = doc("d0")
    c = doc("d1", ref="SVNIT/Acad/EndSem/231/2026-27", events=[], claims=[claim("d1:C1", field=None, old=None, new=None)])
    assert "UNRESOLVED_CLAIM" in codes(assess_with_context(c, [held]))


def test_accepted_edge_removes_the_contest_but_this_is_p3_territory():
    held = doc("d0")
    c = doc("d1", ref="SVNIT/Acad/EndSem/231/2026-27", events=[], claims=[claim("d1:C1")])
    a = assess_with_context(c, [held], [Edge("d1:C1", "d0:E1")])
    assert a.decision == "AUTO_ACCEPT"            # an edge is an input; deciding whether one may exist is certificate work (P3)


def test_upload_order_does_not_change_the_final_ledger_conflict():
    base = fixture("f1_clean_timetable")
    corr = fixture("f2_explicit_corrigendum")
    first = assess_with_context(corr, [base])
    second = assess_with_context(base, [corr])
    assert first.conflicts[0]["live"] == second.conflicts[0]["live"]
    assert second.decision == "REVIEW"                                  # the base notice is now contested too


def test_assessing_a_stored_notice_again_ignores_its_own_stored_copy():
    d = doc()
    assert assess_with_context(d, [d]).decision == "AUTO_ACCEPT"


def test_rule_results_are_included_and_never_use_confidence():
    a = assess_with_context(doc(events=[event(conf=0.1)]))
    assert {r.rule_id for r in a.rules} >= {f"R{i:02d}" for i in (1, 2, 3, 4, 5, 6, 7, 8, 9, 14)}
    assert a.decision == "REVIEW" and not any(r.status == "fail" for r in a.rules)


def test_reasons_are_deterministic():
    d = doc(events=[event(conf=0.5, venue=None, code=None)])
    assert assess_with_context(d).reasons == assess_with_context(d).reasons


# ------------------------------------------------------------------ with a database
def test_assess_reads_held_notices_and_edges_from_the_store(tmp_path):
    conn = db.connect(str(tmp_path / "t.db"))
    base, corr = fixture("f1_clean_timetable"), fixture("f2_explicit_corrigendum")
    db.save_extraction(conn, base.model_dump(mode="json"))
    a = assess(corr, conn)
    assert codes(a) == ["CONTESTED"]
    db.add_edge(conn, "02020202:C1", "01010101:E1", source="human")
    assert assess(corr, conn).decision == "AUTO_ACCEPT"


def test_assess_without_a_store_still_works():
    assert assess(fixture("f1_clean_timetable"), None).decision == "AUTO_ACCEPT"


def test_assess_survives_a_damaged_stored_row(tmp_path):
    conn = db.connect(str(tmp_path / "t.db"))
    db.save_extraction(conn, {"doc_id": "bad", "source_name": "x", "events": [], "claims": []})
    assert assess(fixture("f1_clean_timetable"), conn).decision == "AUTO_ACCEPT"


def test_assess_does_not_write_to_the_store(tmp_path):
    conn = db.connect(str(tmp_path / "t.db"))
    assess(fixture("f1_clean_timetable"), conn)
    assert conn.execute("SELECT COUNT(*) FROM documents").fetchone()[0] == 0
