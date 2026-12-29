"""Exams written as ordinary sentences, and the wording of deadlines.
Strict on purpose: a sentence must name an exam and say it will be held. Two candidates for a value -> null."""
from __future__ import annotations
import re
from typing import Optional
from .aliases import nfc
from . import normalize as N

EXAM = re.compile(r"\b(?:exam(?:ination)?s?|tests?|viva)\b|परीक्षा|પરીક્ષા", re.I)
SCHEDULED = re.compile(
    r"\b(?:will|shall)\s+(?:now\s+)?be\s+(?:held|conducted|organi[sz]ed|taken)\b|\b(?:is|are)\s+(?:to be\s+)?(?:held|conducted|scheduled)\b"
    r"|\bscheduled\s+(?:on|for|to)\b|आयोजित|होगी|ली जाएगी|યોજાશે|લેવાશે|લેવામાં આવશે", re.I)
NOT_AN_EXAM = re.compile(          # other events, and changes (those belong to claims.py)
    r"\b(?:meeting|workshop|seminar|orientation|results?|postponed|preponed|rescheduled|cancel+ed|changed|instead)\b", re.I)
_DEADLINE = re.compile(
    r"\b(?:apply|applications?|pay|paid|payment|submit|submitted|submission|register|registration|upload(?:ed)?|deposit(?:ed)?)\b"
    r"[^.;]{0,80}?\b(?:by|before|till|until|upto|up to)\b|\b(?:latest by|no later than|last day|due date|due by|due on)\b", re.I)
_VENUE_CODE = r"[A-Z]{1,4}-?\d{1,3}[A-Z]?"
_VENUE = re.compile(
    rf"\b(?:in|at|venue\s*[:\-]?)\s+(?:the\s+)?(?:(?:room|hall|lab|classroom)\s*(?:no\.?\s*)?)?({_VENUE_CODE})\b"
    r"|\b(?:room|hall|lab|classroom)\s*(?:no\.?\s*)?(\d{1,4}[A-Z]?)\b"
    rf"|(?:कक्ष|सभागृह|ખંડ|રૂમ)\s*({_VENUE_CODE})", re.I)
_CODE = re.compile(r"\b[A-Z]{2,4}\s?-?\s?\d{3}[A-Z]?\b")


def has_deadline_wording(sentence: str) -> bool:
    return bool(_DEADLINE.search(sentence))


def is_exam_sentence(sentence: str) -> bool:
    s = nfc(sentence)
    return bool(EXAM.search(s) and SCHEDULED.search(s) and not NOT_AN_EXAM.search(s))


def _unique(items) -> list:
    return list(dict.fromkeys(items))


def course_codes(sentence: str) -> list:
    venues = {re.sub(r"[\s-]", "", v.upper()) for v in venues_in(sentence)}
    found = (N.parse_course_code(m) for m in _CODE.findall(sentence))
    return _unique(c for c in found if c and c not in venues)


def venues_in(sentence: str) -> list:
    return _unique(N.clean_venue(a or b or c) for a, b, c in _VENUE.findall(sentence))


def times_in(sentence: str, dates: list) -> list:
    """Times, with the dates blanked first so that 05.12 is not read as a time."""
    t = N.to_ascii_digits(nfc(sentence))
    for d in dates:
        a, b = d.span
        t = t[:a] + " " * (b - a) + t[b:]
    return N.find_times(t)
