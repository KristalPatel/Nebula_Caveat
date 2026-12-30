"""Field-only documents and the total checks."""
from contracts.helpers import missing, present
from contracts.schemas import Conflict, DocField
from trust.assess import assess_with_context
from trust.rules import run_rules

from .factories import EV, doc, event


def F(name, value, conf=0.98):
    x = present(value, value, conf, "test", EV) if value else missing()
    return DocField(name=name, **x.model_dump())


def bill(kind, *fields):
    return doc(events=[], doc_type=kind, fields=list(fields))


def status(d, rule):
    return next(r.status for r in run_rules(d) if r.rule_id == rule)


def codes(a):
    return {r.split(":")[0] for r in a.reasons}


def test_fee_total_pass_fail_not_run():
    parts = F("tuition_fee", "8000"), F("library_fee", "2000"), F("late_fine", "500")
    assert status(bill("fee", *parts, F("total", "10000")), "R15") == "pass"
    assert status(bill("fee", *parts, F("total", "9500")), "R15") == "fail"
    assert status(bill("fee", *parts, F("total", None)), "R15") == "not_run"


def test_receipt_total_and_items():
    items = F("item_1_amount", "120.00"), F("item_2_amount", "180.00")
    good = bill("receipt", *items, F("subtotal", "300.00"), F("tax", "54.00"), F("total", "354.00"))
    assert status(good, "R15") == "pass" and status(good, "R16") == "pass"
    bad = bill("receipt", *items, F("subtotal", "310.00"), F("total", "400.00"))
    assert status(bad, "R15") == "fail" and status(bad, "R16") == "fail"
    bare = bill("receipt", *items, F("total", "300.00"))
    assert status(bare, "R15") == "pass" and status(bare, "R16") == "not_run"


def test_field_only_documents_go_to_review_never_accept():
    for kind in ("fee", "receipt", "internship", "generic", "event"):
        a = assess_with_context(bill(kind, F("total", "100")))
        assert a.decision == "REVIEW" and "TYPE_NEEDS_REVIEW" in codes(a)


def test_wrong_total_fails_despite_high_confidence():
    a = assess_with_context(bill("fee", F("tuition_fee", "8000", 1.0), F("total", "9500", 1.0)))
    assert "CRITICAL_RULE_FAILED" in codes(a)


def test_missing_field_is_flagged():
    a = assess_with_context(bill("internship", F("company", None)))
    assert "FIELD_MISSING" in codes(a)


def test_empty_timetable_is_still_rejected():
    a = assess_with_context(doc(events=[]))
    assert a.decision == "REJECT" and codes(a) == {"NO_CONTENT"}


def test_conflict_carries_both_values_and_sources():
    a = assess_with_context(doc("d2", events=[event("d2:E1", venue="LH-204")], ref="X/2"),
                            [doc("d1", events=[event("d1:E1")])])
    c = next(x for x in a.conflicts if x["field"] == "venue")
    Conflict.model_validate(c)
    assert {v["value"] for v in c["values"]} == {"LH-101", "LH-204"}
    text = " ".join(a.reasons)
    assert "d1.pdf" in text and "d2.pdf" in text and "page 1" in text


def test_fee_total_ignores_non_charge_metadata():
    d = bill(
        "fee",
        F("tuition_fee", "8000"),
        F("student_id", "12345"),
        F("due_date", "2026-12-30"),
        F("total", "8000"),
    )
    assert status(d, "R15") == "pass"


def test_fee_total_counts_generic_charge_label():
    d = bill("fee", F("hostel", "8000"), F("total", "8000"))
    assert status(d, "R15") == "pass"


def test_fee_total_includes_tax_and_gst():
    for name in ("tax", "gst"):
        good = bill("fee", F("tuition_fee", "8000"),
                    F(name, "1440"), F("total", "9440"))
        bad = bill("fee", F("tuition_fee", "8000"),
                   F(name, "1440"), F("total", "8000"))
        assert status(good, "R15") == "pass"
        assert status(bad, "R15") == "fail"
