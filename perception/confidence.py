"""score = source_base x format_ok x structure_ok x agreement (plan 6.3). Starting values are guesses
to be calibrated on dev data; every score ships with a plain-language reason."""
from __future__ import annotations
from typing import Optional

NATIVE_BASE = 0.98


def score(native: bool, ocr_conf: Optional[float] = None, format_ok: bool = True,
          structure: float = 1.0, agreement: float = 1.0, note: str = "") -> tuple[float, str]:
    base = NATIVE_BASE if native else (ocr_conf if ocr_conf is not None else 0.5)
    fmt = 1.0 if format_ok else 0.5
    s = base * fmt * structure * agreement
    src = "native text 0.98" if native else f"OCR word confidence {base:.2f}"
    parts = [src]
    parts.append("format ok" if format_ok else "unusual format x0.5")
    parts.append("clean cell" if structure >= 1.0 else f"merged/inferred cell x{structure:g}")
    if agreement < 1.0:
        parts.append(f"two readings differ x{agreement:g}")
    if note:
        parts.append(note)
    return round(s, 3), "; ".join(parts)
