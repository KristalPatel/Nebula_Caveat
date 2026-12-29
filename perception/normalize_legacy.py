"""Normalisers: dates (day-first), times (24h), digits (Devanagari/Gujarati), codes, aliases.
Each parser returns None when it cannot read the text, never a guess."""
from __future__ import annotations
import re
from dataclasses import dataclass
from typing import Optional
from rapidfuzz import process, fuzz
from .aliases import (MONTHS, WEEKDAYS, nfc, PROGRAMMES, BRANCH_LOOKUP, ALL_BRANCH_WORDS)

_DIGITS = {**{chr(0x966 + i): str(i) for i in range(10)}, **{chr(0xAE6 + i): str(i) for i in range(10)}}
_DIGIT_TABLE = str.maketrans(_DIGITS)


def to_ascii_digits(s: str) -> str:
    """Devanagari (०-९) and Gujarati (૦-૯) digits -> 0-9."""
    return s.translate(_DIGIT_TABLE)


def clean_space(s: str) -> str:
    return re.sub(r"\s+", " ", nfc(s)).strip()


# ---- OCR digit confusions inside numeric tokens ----------------------------------------
_CONF = str.maketrans({"O": "0", "o": "0", "l": "1", "I": "1", "|": "1", "S": "5", "B": "8"})


def fix_digit_confusions(tok: str) -> str:
    return tok.translate(_CONF)


# ---- dates -------------------------------------------------------------------------------
@dataclass
class ParsedDate:
    day: int
    month: int
    year: Optional[int]
    corrected: bool = False      # an OCR confusion was repaired
    span: tuple = (0, 0)

    @property
    def iso(self) -> Optional[str]:
        if self.year is None:
            return None
        # ISO-shaped even if not a real calendar date: rule R02 (checker) must see it.
        return f"{self.year:04d}-{self.month:02d}-{self.day:02d}"


_NUM_DATE = re.compile(r"(?<![\d/.\-])([0-9OolI]{1,2})\s*[-/.]\s*([0-9OolI]{1,2})\s*[-/.]\s*([0-9OolI]{2,4})(?![\d])")
_MONTH_NAMES = sorted(MONTHS, key=len, reverse=True)
_MONTH_RE = "|".join(re.escape(m) for m in _MONTH_NAMES)
_TXT_DATE = re.compile(
    rf"(?<!\d)(\d{{1,2}})\s*(?:st|nd|rd|th)?\s*[-,.\s]*\s*({_MONTH_RE})\.?\s*[-,.\s]*\s*(\d{{4}}|\d{{2}})?(?!\d)", re.I)
_TXT_DATE_MDY = re.compile(
    rf"({_MONTH_RE})\.?\s+(\d{{1,2}})\s*(?:st|nd|rd|th)?\s*,?\s*(\d{{4}})", re.I)


def _year(y: str) -> int:
    n = int(y)
    return 2000 + n if len(y) == 2 else n


def _fuzzy_month(tok: str) -> Optional[int]:
    tok = nfc(tok.lower())
    if tok in MONTHS:
        return MONTHS[tok]
    if len(tok) >= 4:
        m = process.extractOne(tok, list(MONTHS), scorer=fuzz.ratio, score_cutoff=85)
        if m:
            return MONTHS[m[0]]
    return None


def find_dates(text: str) -> list[ParsedDate]:
    """All dates in a text, left to right. Day-first. Years kept exactly as printed."""
    t = to_ascii_digits(nfc(text))
    found: list[ParsedDate] = []
    taken: list[tuple[int, int]] = []
    for m in _NUM_DATE.finditer(t):
        raw = [m.group(1), m.group(2), m.group(3)]
        fixed = [fix_digit_confusions(x) for x in raw]
        if not all(x.isdigit() for x in fixed):
            continue
        d, mo, y = fixed
        found.append(ParsedDate(int(d), int(mo), _year(y), corrected=(fixed != raw), span=m.span()))
        taken.append(m.span())
    for m in _TXT_DATE.finditer(t):
        if any(a <= m.start() < b for a, b in taken):
            continue
        mo = _fuzzy_month(m.group(2))
        if mo is None:
            continue
        y = m.group(3)
        found.append(ParsedDate(int(m.group(1)), mo, _year(y) if y else None, span=m.span()))
        taken.append(m.span())
    for m in _TXT_DATE_MDY.finditer(t):
        if any(a <= m.start() < b for a, b in taken):
            continue
        mo = _fuzzy_month(m.group(1))
        if mo:
            found.append(ParsedDate(int(m.group(2)), mo, _year(m.group(3)), span=m.span()))
    return sorted(found, key=lambda p: p.span[0])


def parse_date(text: str) -> Optional[ParsedDate]:
    ds = find_dates(text)
    return ds[0] if ds else None


# ---- times -------------------------------------------------------------------------------
_TIME = re.compile(
    r"(?<![\d:.])([0-9OolI]{1,2})(?:\s*[:.]\s*([0-9OolI]{2}))?\s*(a\.?\s?m\.?|p\.?\s?m\.?|hrs?\.?)?(?![\d])", re.I)


def _meridiem(s: Optional[str]) -> Optional[str]:
    if not s:
        return None
    s = s.lower().replace(".", "").replace(" ", "")
    return "am" if s.startswith("a") else "pm" if s.startswith("p") else None


def _to_24(h: int, mi: int, mer: Optional[str]) -> Optional[str]:
    if mer == "pm" and h < 12:
        h += 12
    if mer == "am" and h == 12:
        h = 0
    if not (0 <= h <= 24 and 0 <= mi <= 59):
        return None
    return f"{h:02d}:{mi:02d}"


@dataclass
class ParsedTime:
    hhmm: str
    corrected: bool = False


def find_times(text: str) -> list[ParsedTime]:
    """Times in a text. A bare number without ':' or '.' only counts if it has am/pm/hrs."""
    t = to_ascii_digits(nfc(text))
    raw = []
    for m in _TIME.finditer(t):
        hh, mm, mer = m.group(1), m.group(2), m.group(3)
        if mm is None and not mer:
            continue
        fh, fm = fix_digit_confusions(hh), fix_digit_confusions(mm or "00")
        if not (fh.isdigit() and fm.isdigit()):
            continue
        # a ':'-less 'hrs' or 'am' needs a real time-like hour
        raw.append((int(fh), int(fm), _meridiem(mer), (fh, fm) != (hh, mm or "00"), m.start()))
    out: list[ParsedTime] = []
    # meridiem inheritance for ranges like "10:00 - 1:00 PM"
    for i, (h, mi, mer, corr, _) in enumerate(raw):
        if mer is None and i + 1 < len(raw) and raw[i + 1][2] and len(raw) == 2 and i == 0:
            end_h, end_mer = raw[1][0], raw[1][2]
            sh, eh = h % 12, end_h % 12
            same = sh <= eh and h != 12
            mer = end_mer if same else ("am" if end_mer == "pm" else "pm")
        hhmm = _to_24(h, mi, mer)
        if hhmm:
            out.append(ParsedTime(hhmm, corr))
    return out


def parse_time(text: str) -> Optional[ParsedTime]:
    ts = find_times(text)
    return ts[0] if ts else None


# ---- weekday, codes, venue, audience ---------------------------------------------------
def parse_weekday(text: str) -> Optional[str]:
    t = nfc(text.lower())
    for tok in re.findall(r"[^\W\d_]+", t):
        if tok in WEEKDAYS:
            return WEEKDAYS[tok]
    t = t.strip()
    m = process.extractOne(t, list(WEEKDAYS), scorer=fuzz.ratio, score_cutoff=85) if len(t) >= 5 else None
    return WEEKDAYS[m[0]] if m else None


_CODE = re.compile(r"\b([A-Z]{2,4})\s?-?\s?(\d{3}[A-Z]?)\b")
CODE_PATTERN = r"[A-Z]{2,4}\d{3}[A-Z]?"


def parse_course_code(text: str) -> Optional[str]:
    m = _CODE.search(to_ascii_digits(text.upper()))
    return f"{m.group(1)}{m.group(2)}" if m else None


def clean_venue(text: str) -> str:
    t = clean_space(text)
    t = re.sub(r"\b([A-Za-z]{1,4})\s*-\s*(\d{1,3}[A-Za-z]?)\b", r"\1-\2", t)
    return t


def parse_programme(text: str) -> Optional[str]:
    t = nfc(to_ascii_digits(text.lower()))
    for code, pat in PROGRAMMES:
        if re.search(pat, t):
            return code
    return None


_ROMAN = {"i": 1, "ii": 2, "iii": 3, "iv": 4, "v": 5, "vi": 6, "vii": 7, "viii": 8}
_WORD_NUM = {"first": 1, "second": 2, "third": 3, "fourth": 4, "fifth": 5, "sixth": 6,
             "seventh": 7, "eighth": 8, "1st": 1, "2nd": 2, "3rd": 3, "4th": 4, "5th": 5,
             "6th": 6, "7th": 7, "8th": 8}


def _num(tok: str) -> Optional[int]:
    tok = tok.lower().strip(".")
    if tok.isdigit():
        return int(tok)
    return _ROMAN.get(tok) or _WORD_NUM.get(tok)


def parse_year_semester(text: str) -> tuple[Optional[int], Optional[int]]:
    t = to_ascii_digits(nfc(text))
    year = sem = None
    m = re.search(r"\b([IVX]{1,4}|\d|\d(?:st|nd|rd|th)|first|second|third|fourth)\s*[-]?\s*year\b", t, re.I)
    if m:
        year = _num(m.group(1))
    m = re.search(r"\b(?:semester|sem)\.?\s*[-:]?\s*([IVX]{1,4}|\d|\d(?:st|nd|rd|th))\b", t, re.I) or \
        re.search(r"\b([IVX]{1,4}|\d(?:st|nd|rd|th)|first|second|third|fourth|fifth|sixth|seventh|eighth)\s*[-]?\s*(?:semester|sem)\b", t, re.I)
    if m:
        sem = _num(m.group(1))
    return year, sem


def parse_branches(text: str) -> list[str]:
    t = clean_space(text.lower())
    if not t:
        return []
    if any(w in t for w in ALL_BRANCH_WORDS):
        return ["ALL"]
    out = []
    for part in re.split(r"[,/;&]|\band\b", t):
        p = part.strip(" .")
        if p in BRANCH_LOOKUP and BRANCH_LOOKUP[p] not in out:
            out.append(BRANCH_LOOKUP[p])
        else:
            m = process.extractOne(p, list(BRANCH_LOOKUP), scorer=fuzz.ratio, score_cutoff=90) if len(p) > 3 else None
            if m and BRANCH_LOOKUP[m[0]] not in out:
                out.append(BRANCH_LOOKUP[m[0]])
    return out


def parse_academic_year(text: str) -> Optional[str]:
    t = to_ascii_digits(text)
    m = re.search(r"\b(20\d{2})\s*[-–/]\s*(20)?(\d{2})\b", t)
    if not m:
        return None
    a, b = int(m.group(1)), int(m.group(3))
    return f"{a}-{a // 100 * 100 + b}"
