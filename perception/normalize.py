"""Normalisation: digits, dates, times, weekdays, course codes, audience.

Rules: never invent. Keep `raw` beside `value` in the caller. A date printed
without a year returns year=None (we do NOT copy the year from the issue date).
A date that is not a real calendar date (31 Feb) is still returned as an ISO-looking
string with valid=False, so the checking side (rule R02) can fail it.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date
from typing import Optional

# ---- digits (Devanagari U+0966.., Gujarati U+0AE6..) -------------------------
_DIGITS = {}
for _i in range(10):
    _DIGITS[chr(0x0966 + _i)] = str(_i)
    _DIGITS[chr(0x0AE6 + _i)] = str(_i)
_DIGIT_TABLE = str.maketrans(_DIGITS)


def to_ascii_digits(s: str) -> str:
    return s.translate(_DIGIT_TABLE)


# ---- months and weekdays (English, Hindi, Gujarati) ---------------------------
_MONTH_NAMES = {
    1: ["january", "jan", "जनवरी", "જાન્યુઆરી"],
    2: ["february", "feb", "फरवरी", "ફેબ્રુઆરી"],
    3: ["march", "mar", "मार्च", "માર્ચ"],
    4: ["april", "apr", "अप्रैल", "એપ્રિલ"],
    5: ["may", "मई", "મે"],
    6: ["june", "jun", "जून", "જૂન"],
    7: ["july", "jul", "जुलाई", "જુલાઈ"],
    8: ["august", "aug", "अगस्त", "ઓગસ્ટ"],
    9: ["september", "sept", "sep", "सितंबर", "सितम्बर", "સપ્ટેમ્બર"],
    10: ["october", "oct", "अक्टूबर", "ઓક્ટોબર"],
    11: ["november", "nov", "नवंबर", "नवम्बर", "નવેમ્બર"],
    12: ["december", "dec", "दिसंबर", "दिसम्बर", "ડિસેમ્બર"],
}
MONTHS = {name: m for m, names in _MONTH_NAMES.items() for name in names}

WEEKDAY_NAMES = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
_WEEKDAY_ALIASES = {
    0: ["monday", "mon", "सोमवार", "સોમવાર"],
    1: ["tuesday", "tue", "tues", "मंगलवार", "મંગળવાર"],
    2: ["wednesday", "wed", "बुधवार", "બુધવાર"],
    3: ["thursday", "thu", "thur", "thurs", "गुरुवार", "ગુરુવાર"],
    4: ["friday", "fri", "शुक्रवार", "શુક્રવાર"],
    5: ["saturday", "sat", "शनिवार", "શનિવાર"],
    6: ["sunday", "sun", "रविवार", "રવિવાર"],
}
WEEKDAYS = {a: i for i, names in _WEEKDAY_ALIASES.items() for a in names}

_MONTH_RE = "|".join(sorted((re.escape(m) for m in MONTHS), key=len, reverse=True))
_NUMERIC_DATE = re.compile(r"(?<!\d)(\d{1,2})\s*[./-]\s*(\d{1,2})\s*[./-]\s*(\d{4}|\d{2})(?!\d)")
_TEXT_DATE = re.compile(
    rf"(?<!\d)(\d{{1,2}})\s*(?:st|nd|rd|th)?[\s,.\-]*({_MONTH_RE})(?![A-Za-z])\.?(?:[\s,.\-]*(\d{{4}}|\d{{2}})(?!\d))?",
    re.IGNORECASE,
)


@dataclass
class ParsedDate:
    day: int
    month: int
    year: Optional[int]
    raw: str
    span: tuple[int, int]

    @property
    def valid(self) -> bool:
        if self.year is None:
            return False
        try:
            date(self.year, self.month, self.day)
            return True
        except ValueError:
            return False

    @property
    def iso(self) -> Optional[str]:
        """ISO string, or None when the year is missing. Not calendar-validated."""
        if self.year is None:
            return None
        return f"{self.year:04d}-{self.month:02d}-{self.day:02d}"


def find_dates(text: str) -> list[ParsedDate]:
    """All dates in text, day-first. Digits in any script are accepted."""
    t = to_ascii_digits(text)
    found: list[ParsedDate] = []
    for m in _NUMERIC_DATE.finditer(t):
        d, mo, y = int(m.group(1)), int(m.group(2)), m.group(3)
        year = int(y) if len(y) == 4 else 2000 + int(y)
        found.append(ParsedDate(d, mo, year, m.group(0), m.span()))
    taken = [f.span for f in found]
    for m in _TEXT_DATE.finditer(t.lower() if t.isascii() else t):
        if any(s <= m.start() < e for s, e in taken):
            continue
        mon = MONTHS.get(m.group(2).lower())
        if mon is None:
            continue
        year = (int(m.group(3)) if len(m.group(3)) == 4 else 2000 + int(m.group(3))) if m.group(3) else None
        found.append(ParsedDate(int(m.group(1)), mon, year, m.group(0), m.span()))
    found.sort(key=lambda p: p.span[0])
    return found


def parse_date(text: str) -> Optional[ParsedDate]:
    ds = find_dates(text)
    return ds[0] if ds else None


def find_weekday(text: str) -> Optional[str]:
    """Canonical weekday name, including words split into adjacent text fragments."""
    tokens = [t for t in re.split(r"[\s,;:()/|.\-]+", text.lower()) if t]
    for i in range(len(tokens)):
        candidate = ""
        for j in range(i, min(i + 3, len(tokens))):
            candidate += tokens[j]
            if candidate in WEEKDAYS:
                return WEEKDAY_NAMES[WEEKDAYS[candidate]]
    return None


# ---- times ---------------------------------------------------------------------
_TIME = r"(\d{1,2})\s*[:.]\s*(\d{2})\s*(a\.?m\.?|p\.?m\.?|am|pm)?"
_TIME_RANGE = re.compile(
    rf"{_TIME}\s*(?:-|–|—|to|से|થી|till)\s*{_TIME}", re.IGNORECASE
)


def _mer(s: Optional[str]) -> Optional[str]:
    if not s:
        return None
    return "am" if s.lower().startswith("a") else "pm"


def _to24(h: int, mi: int, mer: Optional[str]) -> int:
    if mer == "pm" and h < 12:
        h += 12
    if mer == "am" and h == 12:
        h = 0
    return h * 60 + mi


def parse_time_range(text: str) -> Optional[tuple[str, str, bool]]:
    """Return (start 'HH:MM', end 'HH:MM', ok). ok=False if a value is not a real time."""
    t = to_ascii_digits(text)
    m = _TIME_RANGE.search(t)
    if not m:
        return None
    h1, m1, mer1, h2, m2, mer2 = int(m.group(1)), int(m.group(2)), _mer(m.group(3)), int(m.group(4)), int(m.group(5)), _mer(m.group(6))
    ok = h1 < 24 and h2 < 24 and m1 < 60 and m2 < 60
    if mer1 is None and mer2 is not None and h1 <= 12:
        # start inherits the end marker unless that makes it later than the end
        cand = _to24(h1, m1, mer2)
        end = _to24(h2, m2, mer2)
        mer1 = mer2 if cand <= end else ("am" if mer2 == "pm" else "pm")
    s, e = _to24(h1, m1, mer1), _to24(h2, m2, mer2)
    return f"{s // 60:02d}:{s % 60:02d}", f"{e // 60:02d}:{e % 60:02d}", ok


# ---- course codes, programme, audience ------------------------------------------
COURSE_CODE_RE = re.compile(r"(?<![A-Za-z0-9])([A-Z]{2,4})[\s\-]?(\d{3}[A-Z]?)(?![A-Za-z0-9])")


def normalize_course_code(s: str) -> Optional[str]:
    m = COURSE_CODE_RE.search(s.upper())
    return f"{m.group(1)}{m.group(2)}" if m else None


PROGRAMMES = [
    ("BTECH", r"b\.?\s*tech|बी\.?\s*टेक|બી\.?\s*ટેક"),
    ("MTECH", r"m\.?\s*tech|एम\.?\s*टेक|એમ\.?\s*ટેક"),
    ("MSC", r"m\.?\s*sc|एम\.?\s*एससी|એમ\.?\s*એસસી"),
    ("MBA", r"\bm\.?\s*b\.?\s*a\b|एमबीए|એમબીએ"),
    ("PHD", r"ph\.?\s*d|पीएच\.?\s*डी|પીએચ\.?\s*ડી"),
]
_ROMAN = {"I": 1, "II": 2, "III": 3, "IV": 4, "V": 5, "VI": 6, "VII": 7, "VIII": 8}

BRANCH_ALIASES = {
    "CSE": ["cse", "computer science", "computer engineering", "co"],
    "ECE": ["ece", "electronics and communication", "electronics & communication"],
    "EE": ["ee", "electrical engineering", "electrical"],
    "ME": ["me", "mechanical engineering", "mechanical"],
    "CE": ["ce", "civil engineering", "civil"],
    "CHE": ["che", "chemical engineering", "chemical"],
    "AI": ["ai", "artificial intelligence"],
    "ALL": ["all branches", "all branch", "all"],
}


def _num(token: str) -> Optional[int]:
    token = to_ascii_digits(token).strip().upper()
    if token.isdigit():
        return int(token)
    return _ROMAN.get(token)


def parse_audience(text: str) -> dict:
    """Programme, year, semester and branches from an audience line."""
    t = to_ascii_digits(text)
    prog = None
    for code, pat in PROGRAMMES:
        if re.search(pat, t, re.IGNORECASE):
            prog = code
            break
    year = sem = None
    my = re.search(r"(?:year|वर्ष|વર્ષ)\s*[:\-]?\s*(?:([IVX]+)(?![A-Za-z])|(\d{1,2})(?!\d))|(?:([IVX]+)(?![A-Za-z])|(\d{1,2})(?!\d))(?:st|nd|rd|th)?\s*(?:year|वर्ष|વર્ષ)", t, re.IGNORECASE)
    if my:
        year = _num(next(g for g in my.groups() if g))
    ms = re.search(r"(?:semester|sem\.?|सेमेस्टर|સેમેસ્ટર)\s*[:\-]?\s*(?:([IVX]+)(?![A-Za-z])|(\d{1,2})(?!\d))", t, re.IGNORECASE)
    if ms:
        sem = _num(ms.group(1) or ms.group(2))
    if year is None and prog:  # "B.Tech II (CSE)": roman numeral straight after the programme (OCR: Il -> II)
        mp = re.search(r"(?:b\.?\s*tech|m\.?\s*tech|m\.?\s*sc|ph\.?\s*d)\.?\s*([IVXl1]{1,4})(?![A-Za-z])", t, re.IGNORECASE)
        if mp:
            year = _num(mp.group(1).replace("l", "I").replace("1", "I").upper())
    if sem is None:
        mo = re.search(r"(\d{1,2})\s*(?:st|nd|rd|th)\s*sem", t, re.IGNORECASE)
        if mo:
            sem = int(mo.group(1))
    branches: list[str] = []
    for pm in re.findall(r"\(\s*([A-Za-z]{2,5})\s*\)", t):
        for canon, aliases in BRANCH_ALIASES.items():
            if canon != "ALL" and pm.lower() in aliases and canon not in branches:
                branches.append(canon)
    mb = re.search(r"(?:branch(?:es)?|शाखा|શાખા)\s*[:\-]\s*(.+)", t, re.IGNORECASE)
    if mb:
        tail = mb.group(1)
        if re.search(r"\ball\b", tail, re.IGNORECASE):
            branches = ["ALL"]
        else:
            for canon, aliases in BRANCH_ALIASES.items():
                if canon == "ALL":
                    continue
                for a in aliases:
                    if re.search(rf"(?<![A-Za-z]){re.escape(a)}(?![A-Za-z])", tail, re.IGNORECASE):
                        branches.append(canon)
                        break
    # Recognise explicit "All Branches" phrases even without a "Branches:" label.
    all_aliases = [a for a in BRANCH_ALIASES["ALL"] if a != "all"]
    if any(
        re.search(rf"(?<!\w){re.escape(alias)}(?!\w)", t, re.IGNORECASE)
        for alias in all_aliases
    ):
        branches = ["ALL"]

    return {"programme": prog, "year": year, "semester": sem, "branches": branches}
