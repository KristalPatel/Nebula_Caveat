"""Shared data holders inside perception. Boxes are always page fractions (0-1)."""
from __future__ import annotations
from dataclasses import dataclass, field
from typing import Optional, Any


@dataclass
class Word:
    text: str
    bbox: tuple          # x0,y0,x1,y1 fractions
    conf: Optional[float] = None    # 0-1 for OCR; None for native text


@dataclass
class Line:
    words: list
    @property
    def text(self) -> str:
        return " ".join(w.text for w in self.words)
    @property
    def bbox(self) -> tuple:
        return union_bbox([w.bbox for w in self.words])
    @property
    def conf(self) -> Optional[float]:
        cs = [w.conf for w in self.words if w.conf is not None]
        return sum(cs) / len(cs) if cs else None


@dataclass
class Cell:
    text: str
    bbox: tuple
    conf: Optional[float] = None
    inferred: bool = False       # value carried down from a merged cell


@dataclass
class Table:
    page: int
    rows: list                   # list[list[Cell]]
    method: str = ""


@dataclass
class PageData:
    page_no: int                 # 1-based
    source: str                  # native | tesseract
    words: list
    lines: list
    tables: list = field(default_factory=list)
    quality: dict = field(default_factory=dict)
    steps: list = field(default_factory=list)      # preprocessing steps applied
    image: Any = None            # BGR image actually read (scans) for the Document screen
    second_text: Optional[str] = None   # OCR of the uncleaned image, when cleaning changed it


def union_bbox(boxes) -> tuple:
    boxes = list(boxes)
    if not boxes:
        return (0.0, 0.0, 0.0, 0.0)
    return (min(b[0] for b in boxes), min(b[1] for b in boxes),
            max(b[2] for b in boxes), max(b[3] for b in boxes))


def group_lines(words: list) -> list:
    """Cluster words into visual lines by vertical overlap, then sort left to right."""
    if not words:
        return []
    ws = sorted(words, key=lambda w: (w.bbox[1] + w.bbox[3]) / 2)
    lines, cur, cur_c, cur_h = [], [ws[0]], (ws[0].bbox[1] + ws[0].bbox[3]) / 2, ws[0].bbox[3] - ws[0].bbox[1]
    for w in ws[1:]:
        c, h = (w.bbox[1] + w.bbox[3]) / 2, w.bbox[3] - w.bbox[1]
        if abs(c - cur_c) <= 0.6 * max(h, cur_h, 1e-6):
            cur.append(w)
            cur_c = sum((x.bbox[1] + x.bbox[3]) / 2 for x in cur) / len(cur)
            cur_h = max(cur_h, h)
        else:
            lines.append(Line(sorted(cur, key=lambda x: x.bbox[0])))
            cur, cur_c, cur_h = [w], c, h
    lines.append(Line(sorted(cur, key=lambda x: x.bbox[0])))
    return lines
