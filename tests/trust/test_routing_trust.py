"""B1: routing honours the Week 2 trust reasons ."""
import sqlite3

import pytest

from contracts.schemas import DocField
from store.records import save_record
from trust.assess import assess_with_context
from trust.routing import route_record

from .factories import P, doc, event, missing, unreadable


def record(doc_type="receipt", **over):
    base = {"supported": True, "doc_type": doc_type, "fields": {"total": 100}, "confidence": {"total": 0.99},
            "validation": {"status": "PASSED", "failed_rules": []}, "conflicts": [], "missing_required": [],
            "uncertain_fields": [], "template_issue": None,
            "assessment_reasons": ["ALL_CHECKS_PASSED: every check passed"]}
    if doc_type == "fee":
        base["extraction"] = {"issuer": {"value": "Chief Warden"}}
    base.update(over)
    return base


@pytest.mark.parametrize("reason", [
    "ORPHAN_CLAIM: claim d:C1 changes a notice that is not held",
    "AMBIGUOUS_CLAIM_TARGET: claim d:C1 could refer to a, b",
    "AMBIGUOUS_EVENT_MATCH: a:E1 and b:E1 may be the same event",
    "UNRESOLVED_CLAIM: claim d:C1: no course",
    "IDENTITY_CONFLICT: S1 groups events that do not match",
    "CONTESTED: CS301 venue has competing values: LH-101 vs LH-305",
    "FIELD_MISSING: d:E1 audience is incomplete (programme, year or semester, branches)",
    "FIELD_MISSING: d:E1 venue was not found",
    "FIELD_UNREADABLE: d:E1 date could not be read",
    "FIELD_UNREADABLE: lab_fee could not be read",
    "LOW_CONFIDENCE: d:E1 date confidence 0.80 is below 0.85",
    "ISSUER_MISSING: the issuing authority could not be read",
    "ISSUER_UNKNOWN: X is not a listed issuer",
    "NO_CONTENT: no events and no change claims were found in this notice",
])
def test_blocking_trust_reason_goes_to_review(reason):
    route, reasons = route_record(record("academic_schedule", assessment_reasons=[reason]))
    assert route == "HUMAN_REVIEW"
    assert f"trust: {reason}" in reasons


def _timetable_record(notice):
    """A record for a real contract object, with the reasons the Week 2 assessment actually gives it."""
    assessment = assess_with_context(notice)
    return record("academic_schedule", fields={}, confidence={}, assessment_reasons=assessment.reasons,
                  extraction=notice.model_dump(mode="json"))


def test_clean_timetable_is_accepted():
    clean = doc()
    assert len(clean.events) == 1 and clean.events[0].venue.value == "LH-101"
    assert route_record(_timetable_record(clean)) == ("AUTO_ACCEPT", [])

    # Control: the same notice with its venue blank must not pass, so the fixture is really being checked.
    route, reasons = route_record(_timetable_record(doc(events=[event("d1:E1", venue=None)])))
    assert route == "HUMAN_REVIEW" and any("venue was not found" in r for r in reasons)


@pytest.mark.parametrize("doc_type", ["fee", "receipt"])
def test_clean_bill_is_accepted_despite_the_older_type_rule(doc_type):
    r = record(doc_type, assessment_reasons=[f"TYPE_NEEDS_REVIEW: {doc_type} documents are always checked by a person"])
    assert route_record(r) == ("AUTO_ACCEPT", [])


@pytest.mark.parametrize("doc_type", ["internship", "event", "generic"])
def test_other_types_are_still_reviewed(doc_type):
    route, reasons = route_record(record(doc_type))
    assert route == "HUMAN_REVIEW" and any(x.startswith("document_type:") for x in reasons)


def test_empty_optional_field_alone_does_not_cause_review():
    r = record("fee", fields={"total": 100, "lab_fee": None}, confidence={"total": 0.99, "lab_fee": None},
               assessment_reasons=["FIELD_MISSING: lab_fee was not found", "TYPE_NEEDS_REVIEW: fee"])
    assert route_record(r) == ("AUTO_ACCEPT", [])


def test_missing_required_field_in_trust_reasons_goes_to_review():
    r = record(fields={"total": None}, confidence={"total": None},
               assessment_reasons=["FIELD_MISSING: total was not found"])
    route, reasons = route_record(r)
    assert route == "HUMAN_REVIEW" and "required_field_null: total" in reasons


def test_value_without_a_confidence_goes_to_review():
    r = record(fields={"total": 100, "ref_no": "R1"}, confidence={"total": 0.99, "ref_no": None})
    assert route_record(r)[0] == "HUMAN_REVIEW"


def test_receipt_missing_reference_number_is_informational():
    r = record(validation={"status": "PASSED", "failed_rules": ["R08"]},
               assessment_reasons=["WARNING_RULE_FAILED: R08: Reference number: absent", "TYPE_NEEDS_REVIEW: receipt",
                                   "ISSUER_MISSING: the issuing authority could not be read"])
    assert route_record(r) == ("AUTO_ACCEPT", [])


def test_other_warning_rules_still_block():
    r = record(assessment_reasons=["WARNING_RULE_FAILED: R09 on d:E1: Venue: absent"])
    assert route_record(r)[0] == "HUMAN_REVIEW"


def test_r08_still_blocks_a_fee_notice():
    r = record("fee", validation={"status": "FAILED", "failed_rules": ["R08"]})
    assert route_record(r) == ("HUMAN_REVIEW", ["rule_failed: R08"])


def test_review_is_never_silently_upgraded():
    r = record(route="HUMAN_REVIEW", route_reasons=["cross_document_conflict: venue differs"])
    assert route_record(r) == ("HUMAN_REVIEW", ["cross_document_conflict: venue differs"])


def test_stored_review_record_survives_a_second_save():
    conn = sqlite3.connect(":memory:")
    first = {"doc_id": "d", "source_name": "a.png", "route": "HUMAN_REVIEW"}
    assert save_record(conn, first)
    assert not save_record(conn, {**first, "route": "AUTO_ACCEPT"})
    assert conn.execute("SELECT route, status FROM processed_records").fetchone() == ("HUMAN_REVIEW", "PENDING")


# --- Top-level metadata (issuer, ref_no, ...) lives in record["extraction"], not in record["confidence"] ---

METADATA = ("ref_no", "issue_date", "issuer", "title", "academic_year")


def _bill_record(doc_type, **metadata):
    """A fee or receipt built from real contract objects, with the reasons the Week 2 assessment gives it."""
    bill = doc(events=[], doc_type=doc_type, fields=[DocField(name="total", **P("100").model_dump())])
    bill = bill.model_copy(update=metadata)       # set afterwards: doc() rewraps some of these arguments
    return record(doc_type, assessment_reasons=assess_with_context(bill).reasons,
                  extraction=bill.model_dump(mode="json"))


def test_fee_with_a_low_confidence_issuer_goes_to_review():
    assert route_record(_bill_record("fee")) == ("AUTO_ACCEPT", [])           # same bill, issuer read well
    r = _bill_record("fee", issuer=P("Chief Warden", 0.70))
    assert route_record(r) == ("HUMAN_REVIEW", ["low_confidence: issuer confidence is below 0.85"])


@pytest.mark.parametrize("name", METADATA)
def test_low_confidence_metadata_goes_to_review(name):
    route, reasons = route_record(_bill_record("receipt", **{name: P("x", 0.70)}))
    assert route == "HUMAN_REVIEW" and f"low_confidence: {name} confidence is below 0.85" in reasons


@pytest.mark.parametrize("name", METADATA)
def test_metadata_at_the_threshold_is_accepted(name):
    assert route_record(_bill_record("receipt", **{name: P("x", 0.85)})) == ("AUTO_ACCEPT", [])


@pytest.mark.parametrize("name", METADATA)
def test_empty_metadata_alone_does_not_cause_review(name):
    assert route_record(_bill_record("receipt", **{name: missing()})) == ("AUTO_ACCEPT", [])


@pytest.mark.parametrize("name", METADATA)
@pytest.mark.parametrize("confidence", [0.0, None, 0.99])
def test_unreadable_metadata_always_goes_to_review(name, confidence):
    item = unreadable("??", "smudged").model_copy(update={"confidence": confidence})
    route, reasons = route_record(_bill_record("receipt", **{name: item}))
    assert route == "HUMAN_REVIEW" and f"unreadable_field: {name}" in reasons


def test_metadata_marked_present_without_a_confidence_goes_to_review():
    r = _bill_record("receipt")
    r["extraction"]["title"] = {"value": "x", "state": "present", "confidence": None}
    assert route_record(r)[0] == "HUMAN_REVIEW"
