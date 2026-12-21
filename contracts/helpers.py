"""Small constructors so nobody hand-builds Extracted objects wrongly."""
from typing import Optional
from .schemas import Extracted, FieldState, Evidence


def missing(reason: str = "not found in the document") -> Extracted:
    return Extracted(state=FieldState.MISSING, confidence=None, confidence_reason=reason)


def unreadable(raw: Optional[str], reason: str, confidence: float = 0.0,
               evidence: Optional[Evidence] = None) -> Extracted:
    return Extracted(raw=raw, value=None, state=FieldState.UNREADABLE,
                     confidence=confidence, confidence_reason=reason, evidence=evidence)


def present(raw: str, value: str, confidence: float, reason: str,
            evidence: Optional[Evidence] = None) -> Extracted:
    return Extracted(raw=raw, value=value, state=FieldState.PRESENT,
                     confidence=round(float(confidence), 3), confidence_reason=reason,
                     evidence=evidence)
