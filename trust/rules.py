"""Validation rules R01-R09. They never read OCR confidence."""
import re
from datetime import date, time

from pydantic import ValidationError

from contracts.schemas import Event, ExtractionResult, RuleResult

CRITICAL = {"R01", "R02", "R03", "R04", "R06"}
COURSE_CODE = re.compile(r"^[A-Z]{2,4}\d{3}[A-Z]?$")
REF_NO = re.compile(r"^[\w().&\- ]+(/[\w().&\- ]+)+$")
NO_VENUE = {"DEADLINE"}


def _result(rule_id, status, message, field=None, event_id=None):
    return RuleResult(
        rule_id=rule_id, status=status, message=message, event_id=event_id,
        severity="critical" if rule_id in CRITICAL else "warning",
        evidence=field.evidence if field else None)


def _value(field):
    """The value only if it was actually read."""
    return field.value if field.state.value == "present" and field.value else None


def _date(text):
    try:
        return date.fromisoformat(text) if text else None
    except ValueError:
        return None


def _time(text):
    try:
        return time.fromisoformat(text) if text else None
    except ValueError:
        return None


def r02_date_exists(e: Event):
    text = _value(e.date)
    if not text:
        return _result("R02", "not_run", "No date to check", e.date, e.event_id)
    ok = _date(text) is not None
    return _result("R02", "pass" if ok else "fail",
                   f"{text} is {'a real' if ok else 'not a real'} date", e.date, e.event_id)


def r03_weekday(e: Event):
    day, printed = _date(_value(e.date)), _value(e.weekday_printed)
    if not day or not printed:
        return _result("R03", "not_run", "Date or weekday missing", e.date, e.event_id)
    actual = day.strftime("%A")
    ok = printed.strip().lower()[:3] == actual.lower()[:3]
    return _result("R03", "pass" if ok else "fail",
                   f"{day.isoformat()} is {actual}, notice prints {printed}", e.date, e.event_id)


def r04_year(e: Event, result: ExtractionResult):
    day = _date(_value(e.date))
    issued = _date(_value(result.issue_date))
    years = re.findall(r"\d{4}", _value(result.academic_year) or "")
    if not day or not (issued or years):
        return _result("R04", "not_run", "Nothing to compare the year with", e.date, e.event_id)
    problems = []
    if issued and day.year not in (issued.year, issued.year + 1):
        problems.append(f"issued {issued.isoformat()}")
    if years and not int(years[0]) <= day.year <= int(years[0]) + 1:
        problems.append(f"academic year {result.academic_year.value}")
    if problems:
        return _result("R04", "fail", f"Year {day.year} contradicts " + " and ".join(problems),
                       e.date, e.event_id)
    return _result("R04", "pass", f"Year {day.year} is consistent", e.date, e.event_id)


def r05_not_before_issue(e: Event, result: ExtractionResult):
    day, issued = _date(_value(e.date)), _date(_value(result.issue_date))
    if result.claims or not day or not issued:
        return _result("R05", "not_run", "Change notice or date missing", e.date, e.event_id)
    ok = day >= issued
    return _result("R05", "pass" if ok else "fail",
                   f"Event {day.isoformat()}, issued {issued.isoformat()}", e.date, e.event_id)


def r06_times(e: Event):
    start, end = _time(_value(e.start)), _time(_value(e.end))
    if start is None or end is None:
        return _result("R06", "not_run", "Start or end time missing", e.start, e.event_id)
    minutes = (end.hour * 60 + end.minute) - (start.hour * 60 + start.minute)
    ok = 15 <= minutes <= 240
    return _result("R06", "pass" if ok else "fail",
                   f"Duration is {minutes} minutes (allowed 15 to 240)", e.start, e.event_id)


def r07_course_code(e: Event):
    code = _value(e.course_code)
    if not code:
        return _result("R07", "not_run", "No course code", e.course_code, e.event_id)
    ok = bool(COURSE_CODE.match(code))
    return _result("R07", "pass" if ok else "fail",
                   f"Course code {code}", e.course_code, e.event_id)


def r08_reference(result: ExtractionResult):
    if not result.supported:
        return _result("R08", "not_run", "Unsupported document", result.ref_no)
    ref = _value(result.ref_no)
    ok = bool(ref and REF_NO.match(ref) and any(c.isdigit() for c in ref))
    return _result("R08", "pass" if ok else "fail",
                   f"Reference number: {ref or 'absent'}", result.ref_no)


def r09_venue(e: Event):
    if e.activity in NO_VENUE:
        return _result("R09", "not_run", "Activity needs no venue", e.venue, e.event_id)
    venue = _value(e.venue)
    return _result("R09", "pass" if venue else "fail",
                   f"Venue: {venue or 'absent'}", e.venue, e.event_id)


def run_rules(data: ExtractionResult | dict) -> list[RuleResult]:
    """R01 first. If the input does not match the schema, nothing else runs."""
    try:
        raw = data.model_dump() if isinstance(data, ExtractionResult) else data
        result = ExtractionResult.model_validate(raw)
    except ValidationError as err:
        return [_result("R01", "fail", f"Schema errors: {err.error_count()}")]
    out = [_result("R01", "pass", "Matches the schema"), r08_reference(result)]
    for e in result.events:
        out += [r02_date_exists(e), r03_weekday(e), r04_year(e, result),
                r05_not_before_issue(e, result), r06_times(e), r07_course_code(e), r09_venue(e)]
    return out
