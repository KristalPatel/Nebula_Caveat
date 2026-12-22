"""Decision policy settings. Thresholds live in policy.yaml, not in code.

P2 holds only what the assessment needs. P3 adds issuer-override rules for the certificate (check C6)."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import yaml

DEFAULT_CRITICAL_FIELDS = ("course_code", "audience", "date", "start", "end", "venue")


@dataclass(frozen=True)
class Policy:
    confidence_threshold: float = 0.85
    critical_fields: tuple = DEFAULT_CRITICAL_FIELDS
    # Empty means "do not restrict issuers"; a missing issuer still goes to review.
    known_issuers: tuple = ()

    def __post_init__(self):
        if not 0.0 <= self.confidence_threshold <= 1.0:
            raise ValueError("confidence_threshold must be between 0 and 1")
        unknown = set(self.critical_fields) - set(DEFAULT_CRITICAL_FIELDS)
        if unknown:
            raise ValueError(f"unknown critical fields: {sorted(unknown)}")

    @classmethod
    def from_dict(cls, data: dict) -> "Policy":
        known = {"confidence_threshold", "critical_fields", "known_issuers"}
        extra = set(data) - known
        if extra:
            raise ValueError(f"unknown policy settings: {sorted(extra)}")
        kw = {}
        if "confidence_threshold" in data:
            kw["confidence_threshold"] = float(data["confidence_threshold"])
        if "critical_fields" in data:
            kw["critical_fields"] = tuple(data["critical_fields"])
        if "known_issuers" in data:
            kw["known_issuers"] = tuple(data["known_issuers"] or ())
        return cls(**kw)


def load_policy(path: str | Path = "policy.yaml") -> Policy:
    with open(path, encoding="utf-8") as fh:
        data = yaml.safe_load(fh) or {}
    if not isinstance(data, dict):
        raise ValueError("policy file must contain a mapping")
    return Policy.from_dict(data)
