"""CAVEAT contract v1.1 (v1.0 frozen 19 Dec; 1.1 adds only optional fields, 26 Dec). Owner: A (Kristal). Approver: B.

Perception (A) produces ExtractionResult. Trust (B) consumes it and produces Assessment.
Change procedure: issue -> both agree -> A edits -> version bump -> fixtures updated
-> both test suites pass -> both approve the PR.
"""
from datetime import date
from enum import Enum
from typing import Literal, Optional
from pydantic import BaseModel, Field

SCHEMA_VERSION = "1.1"


class FieldState(str, Enum):
    PRESENT = "present"
    MISSING = "missing"
    UNREADABLE = "unreadable"


class Evidence(BaseModel):
    page: int
    bbox: tuple[float, float, float, float]   # x0,y0,x1,y1 as page fractions
    snippet: str                              # exact text read


class Extracted(BaseModel):
    raw: Optional[str] = None
    value: Optional[str] = None               # ISO date, HH:MM, clean text
    state: FieldState
    confidence: Optional[float] = Field(None, ge=0, le=1)
    confidence_reason: str = ""
    evidence: Optional[Evidence] = None


class DocField(Extracted):
    """A named value from a notice that is not a timetable row, e.g. apply_by, tuition_fee."""
    name: str


class Audience(BaseModel):
    programme: Optional[str] = None           # BTECH, MSC, MBA, PHD
    year: Optional[int] = None
    semester: Optional[int] = None
    branches: list[str] = []                  # ["ALL"] if stated; [] unknown


class Event(BaseModel):
    event_id: str
    activity: str                             # END_SEM, MAKEUP, DEADLINE ...
    course_code: Extracted
    course_name: Extracted
    audience: Audience
    date: Extracted
    weekday_printed: Extracted
    start: Extracted
    end: Extracted
    venue: Extracted


class ChangeClaim(BaseModel):
    claim_id: str
    kind: Literal["CORRECTS", "SUPERSEDES", "CANCELS", "EXTENDS", "REFERENCES"]
    target_ref: Optional[str] = None
    target_date: Optional[date] = None
    field: Optional[str] = None
    old_value: Optional[str] = None
    new_value: Optional[str] = None
    event_id: Optional[str] = None
    evidence: Evidence


class ExtractionResult(BaseModel):
    schema_version: str = SCHEMA_VERSION
    doc_id: str                               # SHA-256 of the file
    source_name: str
    supported: bool
    unsupported_reason: Optional[str] = None
    language: Optional[str] = None            # en, hi, gu (new in v2)
    script: Optional[str] = None              # Latin, Devanagari, Gujarati (new in v2)
    ref_no: Extracted
    issue_date: Extracted
    issuer: Extracted
    title: Extracted
    academic_year: Extracted
    doc_type: Optional[str] = None            # academic_schedule, internship, fee, event, generic
    fields: list[DocField] = []
    events: list[Event] = []
    claims: list[ChangeClaim] = []
    quality: dict[str, float] = {}
    engine: str                               # native | tesseract | paddle
    seconds: float
    warnings: list[str] = []


class RuleResult(BaseModel):
    rule_id: str
    status: Literal["pass", "fail", "not_run"]
    severity: Literal["critical", "warning"]
    message: str
    event_id: Optional[str] = None
    evidence: Optional[Evidence] = None


class ConflictValue(BaseModel):
    value: Optional[str] = None
    doc_id: str
    source_name: str
    evidence: Optional[Evidence] = None


class Conflict(BaseModel):
    """Shape of each entry in Assessment.conflicts."""
    subject: str                              # which event or field, readable by a person
    field: str
    kind: Literal["within_document", "cross_document", "cross_attempt"]
    values: list[ConflictValue] = Field(min_length=2)   # every competing value is kept
    explanation: str


class Suggestion(BaseModel):
    """A proposed fix. The value read is never overwritten."""
    suggestion_id: str
    subject: str
    field: str
    read_value: Optional[str] = None
    suggested_value: Optional[str] = None     # None: flag it, but the right value is not known
    reason: str
    evidence: list[Evidence] = []
    status: Literal["pending", "accepted", "rejected"] = "pending"


class Assessment(BaseModel):
    doc_id: str
    decision: Literal["AUTO_ACCEPT", "REVIEW", "REJECT"]
    reasons: list[str]
    rules: list[RuleResult]
    matches: list[dict]
    certificates: list[dict]
    conflicts: list[dict]
    suggestions: list[Suggestion] = []
