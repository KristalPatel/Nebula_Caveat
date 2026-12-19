import pytest


from trust.rules import run_rules  # noqa: E402


def f(value=None):
    return {"value": value, "state": "present" if value else "missing"}


def doc(event=None, **over):
    ev = {"event_id": "e1", "activity": "END_SEM", "course_code": f("MS114"),
          "course_name": f("Maths"), "audience": {}, "date": f("2025-02-11"),
          "weekday_printed": f("Tuesday"), "start": f("11:00"), "end": f("12:30"),
          "venue": f("CA-30")}
    ev.update(event or {})
    base = {"doc_id": "d", "source_name": "n.pdf", "supported": True,
            "ref_no": f("DoHSS/Exam/395/2024-2025"), "issue_date": f("2025-02-10"),
            "issuer": f("DoHSS"), "title": f("Timetable"), "academic_year": f("2024-2025"),
            "events": [ev], "engine": "native", "seconds": 0.1}
    base.update(over)
    return base


def status(data, rule_id):
    return next(r.status for r in run_rules(data) if r.rule_id == rule_id)


@pytest.mark.parametrize("rule_id", [f"R0{i}" for i in range(1, 10)])
def test_clean_notice_passes(rule_id):
    assert status(doc(), rule_id) == "pass"


@pytest.mark.parametrize("rule_id, data", [
    ("R01", {"doc_id": "d"}),
    ("R02", doc({"date": f("2025-02-31")})),
    ("R03", doc({"weekday_printed": f("Friday")})),
    ("R04", doc({"date": f("2024-02-11")})),
    ("R05", doc({"date": f("2025-02-01")})),
    ("R06", doc({"end": f("10:00")})),
    ("R07", doc({"course_code": f("M-1")})),
    ("R08", doc(ref_no=f())),
    ("R09", doc({"venue": f()})),
])
def test_fail(rule_id, data):
    assert status(data, rule_id) == "fail"


@pytest.mark.parametrize("rule_id, data", [
    ("R02", doc({"date": f()})),
    ("R03", doc({"weekday_printed": f()})),
    ("R04", doc(issue_date=f(), academic_year=f())),
    ("R05", doc(issue_date=f())),
    ("R06", doc({"start": f()})),
    ("R07", doc({"course_code": f()})),
    ("R08", doc(supported=False)),
    ("R09", doc({"activity": "DEADLINE"})),
])
def test_not_run(rule_id, data):
    assert status(data, rule_id) == "not_run"


def test_r01_failure_stops_the_rest():
    assert [r.rule_id for r in run_rules({})] == ["R01"]
def test_r05_checks_each_event_when_document_contains_claims():
    claim = {
        "claim_id": "d:C1",
        "kind": "CORRECTS",
        "target_ref": "SVNIT/Acad/Exam/1/2024-25",
        "target_date": "2025-02-10",
        "field": "venue",
        "old_value": "CA-30",
        "new_value": "CA-31",
        "event_id": "course:CS201",
        "evidence": {
            "page": 1,
            "bbox": [0.1, 0.1, 0.9, 0.2],
            "snippet": "Venue changed from CA-30 to CA-31"
        }
    }

    notice = doc(claims=[claim])

    second_event = {
        **notice["events"][0],
        "event_id": "e2",
        "date": f("2025-02-01"),
        "weekday_printed": f("Saturday")
    }

    notice["events"].append(second_event)

    r05_results = {
        r.event_id: r.status
        for r in run_rules(notice)
        if r.rule_id == "R05"
    }

    assert r05_results == {
        "e1": "pass",
        "e2": "fail"
    }
    claim = {
        "claim_id": "d:C1",
        "kind": "CORRECTS",
        "target_ref": "SVNIT/Acad/Exam/1/2024-25",
        "target_date": "2025-02-10",
        "field": "venue",
        "old_value": "CA-30",
        "new_value": "CA-31",
        "event_id": "course:CS201",
        "evidence": {
            "page": 1,
            "bbox": [0.1, 0.1, 0.9, 0.2],
            "snippet": "Venue changed from CA-30 to CA-31"
        }
    }

    valid_notice = doc(claims=[claim])
    invalid_notice = doc(
        {"date": f("2025-02-01")},
        claims=[claim]
    )

    assert status(valid_notice, "R05") == "pass"
    assert status(invalid_notice, "R05") == "fail"