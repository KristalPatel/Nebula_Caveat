"""Validation rules R01-R14. They never read OCR confidence."""
import re
from datetime import date, time
from decimal import Decimal, InvalidOperation
from typing import Optional, Sequence

from pydantic import ValidationError

from contracts.schemas import ChangeClaim, Event, ExtractionResult, RuleResult
from trust.matcher import audience_relation

CRITICAL = {"R01", "R02", "R03", "R04", "R06", "R10", "R12", "R14", "R15", "R16"}
CHANGE_KINDS_NEEDING_VALUE = {"CORRECTS", "SUPERSEDES", "EXTENDS"}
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
    if not day or not issued:
        return _result("R05", "not_run", "Event date or issue date missing", e.date, e.event_id)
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


def _minutes(text):
    t = _time(text)
    return None if t is None else t.hour * 60 + t.minute


def _slot(e: Event):
    """(date, start, end) in comparable form, or None when any part is unreadable."""
    day, s, f = _date(_value(e.date)), _minutes(_value(e.start)), _minutes(_value(e.end))
    return None if day is None or s is None or f is None or f <= s else (day, s, f)


def _overlap(a, b) -> Optional[bool]:
    if a is None or b is None:
        return None
    return a[0] == b[0] and a[1] < b[2] and b[1] < a[2]


def _pair_scan(e: Event, others: Sequence[Event], clash_test):
    """-> (clashing events, number of pairs that could actually be compared)"""
    clashes, compared = [], 0
    for o in others:
        if o.event_id == e.event_id:
            continue
        verdict = clash_test(e, o)
        if verdict is None:
            continue
        compared += 1
        if verdict:
            clashes.append(o)
    return clashes, compared


def _same_exam(e: Event, o: Event) -> bool:
    a, b = _value(e.course_code), _value(o.course_code)
    return bool(a and b and a.replace(" ", "").upper() == b.replace(" ", "").upper())


def _audience_clash(e: Event, o: Event):
    if _same_exam(e, o):
        return None
    relation = audience_relation(e.audience, o.audience)
    if relation == "disjoint":
        return False                  # different students: verifiably no audience clash
    if relation == "unknown":
        return None
    return _overlap(_slot(e), _slot(o))


def _venue_clash(e: Event, o: Event):
    v1 = (_value(e.venue) or "").upper().replace(" ", "")
    v2 = (_value(o.venue) or "").upper().replace(" ", "")

    if not v1 or not v2 or _same_exam(e, o):
        return None

    if v1 != v2:
        return False

    return _overlap(_slot(e), _slot(o))

def r10_audience_clash(e: Event, events: Sequence[Event]):
    clashes, compared = _pair_scan(e, events, _audience_clash)
    if clashes:
        names = ", ".join(sorted(_value(c.course_code) or c.event_id for c in clashes))
        return _result("R10", "fail", f"Overlaps in time for the same audience with {names}", e.date, e.event_id)
    if compared:
        return _result("R10", "pass", "No other exam overlaps for this audience", e.date, e.event_id)
    return _result("R10", "not_run", "No comparable exam (audience or time unknown, or only one event)",
                   e.date, e.event_id)


def r11_venue_clash(e: Event, events: Sequence[Event]):
    clashes, compared = _pair_scan(e, events, _venue_clash)
    if clashes:
        names = ", ".join(sorted(_value(c.course_code) or c.event_id for c in clashes))
        return _result("R11", "fail", f"Same room and time as {names} (no shared sitting can be stated)",
                       e.venue, e.event_id)
    if compared:
        return _result("R11", "pass", "No other course uses this room at this time", e.venue, e.event_id)
    return _result("R11", "not_run", "No comparable event (venue or time unknown, or only one event)",
                   e.venue, e.event_id)


def r12_claim_target(c: ChangeClaim):
    label = f"Claim {c.claim_id} ({c.kind})"
    if c.kind == "REFERENCES":
        return _claim_result("R12", "not_run", f"{label} asserts no change", c)
    problems = []
    if not (c.target_ref or c.target_date):
        problems.append("no target notice")
    if c.kind in CHANGE_KINDS_NEEDING_VALUE and not c.new_value:
        problems.append("no new value")
    if problems:
        return _claim_result("R12", "fail", f"{label} has " + " and ".join(problems), c)
    return _claim_result("R12", "pass", f"{label} names its target" + ("" if c.kind == "CANCELS" else " and new value"), c)


def r13_value_changes(c: ChangeClaim):
    label = f"Claim {c.claim_id}"
    if not c.old_value or not c.new_value:
        return _claim_result("R13", "not_run", f"{label}: old or new value not stated", c)
    same = c.old_value.strip().upper() == c.new_value.strip().upper()
    return _claim_result("R13", "fail" if same else "pass",
                         f"{label}: new value {'equals' if same else 'differs from'} old value ({c.old_value})", c)


def _claim_result(rule_id, status, message, c: ChangeClaim):
    return RuleResult(rule_id=rule_id, status=status, message=message, event_id=None,
                      severity="critical" if rule_id in CRITICAL else "warning", evidence=c.evidence)

def canonical_content(result: ExtractionResult) -> tuple:
    """What a notice says, independent of order, scan quality and file bytes."""
    events = [
        (
            e.activity,
            _value(e.course_code),
            e.audience.programme,
            e.audience.year,
            e.audience.semester,
            tuple(sorted(e.audience.branches)),
            _value(e.date),
            _value(e.start),
            _value(e.end),
            _value(e.venue),
        )
        for e in result.events
    ]

    claims = [
        (
            c.kind,
            c.target_ref,
            str(c.target_date),
            c.field,
            c.old_value,
            c.new_value,
            c.event_id if (c.event_id or "").startswith("course:") else None,
        )
        for c in result.claims
    ]

    return (
        tuple(sorted(events, key=repr)),
        tuple(sorted(claims, key=repr)),
    )

def r14_same_reference(result: ExtractionResult, others: Sequence[ExtractionResult]):
    ref = (_value(result.ref_no) or "").replace(" ", "").upper()
    if not ref:
        return _result("R14", "not_run", "No reference number to compare", result.ref_no)
    same_ref = [o for o in others if o.doc_id != result.doc_id and o.supported
                and (_value(o.ref_no) or "").replace(" ", "").upper() == ref]
    if not same_ref:
        return _result("R14", "not_run", "No other held notice has this reference number", result.ref_no)
    mine = canonical_content(result)
    different = sorted(o.doc_id[:8] for o in same_ref if canonical_content(o) != mine)
    if different:
        return _result("R14", "fail", f"Reference {_value(result.ref_no)} is already held with different content "
                       f"(document {', '.join(different)})", result.ref_no)
    return _result("R14", "pass", "Same reference number, same content", result.ref_no)


SUM_TYPES = {"fee", "receipt"}
ROUNDING = Decimal("1")                                   # one currency unit of rounding is allowed
ITEM_AMOUNT = re.compile(r"^item_\d+_amount$")
FEE_METADATA = re.compile(
    r"^(?:student|invoice|bill|receipt|reference|ref|account|roll|phone|mobile|email|"
    r"payer|customer|transaction|order|due|issue|apply|semester|academic_year|year|"
    r"id|no|number|date|time|code|name|qty|quantity|count|total|subtotal|"
    r"discount|cash|change|paid)(?:_|$)",
    re.I,
)
NOT_A_CHARGE = re.compile(r"fine|penalty|late|विलंब|દંડ|દંડ")


def _amount(f):
    try:
        return Decimal(_value(f)) if _value(f) else None
    except InvalidOperation:
        return None


def _compare(rule_id, label, parts, printed):
    """parts: amounts that should add up to the `printed` field. Anything unreadable means not_run."""
    amounts, target = [_amount(f) for f in parts], _amount(printed) if printed else None
    if not parts or target is None or any(a is None for a in amounts):
        return _result(rule_id, "not_run", f"{label}: an amount is missing or unreadable", printed)
    got = sum(amounts)
    ok = abs(got - target) <= ROUNDING
    return _result(rule_id, "pass" if ok else "fail",
                   f"{label} add to {got}; printed {printed.name} is {target}", printed)


def sum_rules(result: ExtractionResult) -> list[RuleResult]:
    """R15 the total matches its parts. R16 (receipts) the items match the subtotal."""
    if result.doc_type not in SUM_TYPES:
        return []
    named: dict = {}
    for f in result.fields:
        named.setdefault(f.name, []).append(f)
    totals = named.get("total", [])
    total = totals[0] if len(totals) == 1 else None
    if result.doc_type == "fee":
        charges = [
            f for f in result.fields
            if f.name != "total"
            and not FEE_METADATA.match(f.name)
            and not NOT_A_CHARGE.search(f.name)
        ]
        return [_compare("R15", "Charges (fines not counted)", charges, total)]
    items = [f for f in result.fields if ITEM_AMOUNT.match(f.name)]
    subtotal = named.get("subtotal", [None])[0]
    base = [subtotal] if subtotal else items
    extra = named.get("tax", []) + named.get("service_charge", [])
    off = [_amount(f) for f in named.get("discount", [])]
    if total is None or not base or any(a is None for a in off + [_amount(f) for f in base + extra]) or _amount(total) is None:
        first = _result("R15", "not_run", "Receipt total: an amount is missing or unreadable", total)
    else:
        got = sum(_amount(f) for f in base + extra) - sum(abs(a) for a in off)
        ok = abs(got - _amount(total)) <= ROUNDING
        first = _result("R15", "pass" if ok else "fail",
                        f"Subtotal plus tax and service, less discount, is {got}; printed total is {_amount(total)}", total)
    second = (_compare("R16", "Items", items, subtotal) if subtotal
              else _result("R16", "not_run", "No subtotal printed", total))
    return [first, second]


def _coerce(data):
    if isinstance(data, ExtractionResult):
        return data
    return ExtractionResult.model_validate(data)


def run_rules(data: ExtractionResult | dict, others: Optional[Sequence[ExtractionResult | dict]] = None) -> list[RuleResult]:
    """R01 first. If the input does not match the schema, nothing else runs.
    `others` are other held notices (needed only by R14); R10 and R11 compare events inside this notice."""
    try:
        result = _coerce(data)
    except ValidationError as err:
        return [_result("R01", "fail", f"Schema errors: {err.error_count()}")]
    held = []
    for o in others or []:
        try:
            held.append(_coerce(o))
        except ValidationError:
            continue
    out = [_result("R01", "pass", "Matches the schema"), r08_reference(result)]
    for e in result.events:
        out += [r02_date_exists(e), r03_weekday(e), r04_year(e, result),
                r05_not_before_issue(e, result), r06_times(e), r07_course_code(e), r09_venue(e),
                r10_audience_clash(e, result.events), r11_venue_clash(e, result.events)]
    out += sum_rules(result)
    for c in result.claims:
        out += [r12_claim_target(c), r13_value_changes(c)]
    out.append(r14_same_reference(result, held) if result.supported
               else _result("R14", "not_run", "Unsupported document", result.ref_no))
    return out
