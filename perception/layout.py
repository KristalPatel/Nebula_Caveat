"""Shared page model: words with boxes (page fractions) grouped into lines.

Native text and OCR both produce Page objects, so extraction has ONE code path.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from statistics import median


@dataclass
class Word:
    text: str
    x0: float
    y0: float
    x1: float
    y1: float
    conf: float  # 0..1 (native text = 0.98 base, OCR = mean word confidence / 100)

    @property
    def yc(self) -> float:
        return (self.y0 + self.y1) / 2


@dataclass
class Line:
    words: list[Word]

    @property
    def text(self) -> str:
        return " ".join(w.text for w in self.words)

    @property
    def bbox(self) -> tuple[float, float, float, float]:
        return union_bbox(self.words)

    @property
    def conf(self) -> float:
        return sum(w.conf for w in self.words) / max(len(self.words), 1)


@dataclass
class Page:
    index: int  # 1-based
    words: list[Word]
    source: str  # "native" | "tesseract"
    lines: list[Line] = field(default_factory=list)

    def build_lines(self) -> "Page":
        self.lines = group_words_into_lines(self.words)
        return self


def union_bbox(words: list[Word]) -> tuple[float, float, float, float]:
    if not words:
        return (0.0, 0.0, 0.0, 0.0)
    return (
        round(min(w.x0 for w in words), 4),
        round(min(w.y0 for w in words), 4),
        round(max(w.x1 for w in words), 4),
        round(max(w.y1 for w in words), 4),
    )


def group_words_into_lines(words: list[Word]) -> list[Line]:
    if not words:
        return []
    heights = [w.y1 - w.y0 for w in words if w.y1 > w.y0]
    tol = 0.6 * (median(heights) if heights else 0.01)
    ordered = sorted(words, key=lambda w: w.yc)
    lines: list[list[Word]] = []
    centres: list[float] = []
    for w in ordered:
        if lines and abs(w.yc - centres[-1]) <= tol:
            lines[-1].append(w)
            centres[-1] = sum(x.yc for x in lines[-1]) / len(lines[-1])
        else:
            lines.append([w])
            centres.append(w.yc)
    return [Line(sorted(ws, key=lambda w: w.x0)) for ws in lines]
