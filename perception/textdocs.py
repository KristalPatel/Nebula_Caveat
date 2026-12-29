"""Typed input: TXT, DOCX and pasted text. There is nothing to OCR, so the text is laid out on a virtual page
and then treated like a digital PDF. Headers, footers and pictures inside a DOCX are not read."""
from __future__ import annotations
import textwrap
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from .aliases import nfc
from .common import Cell, PageData, Table as Grid, Word, group_lines
from . import tables as Tables

PER_PAGE, TOP, PITCH, HEIGHT, LEFT, CHAR = 28, 0.13, 0.027, 0.015, 0.08, 0.0095
W, H = 1240, 1754


def _rows(path: str) -> list:
    """The document as rows; each row is a list of (x position, text)."""
    if path.lower().endswith(".docx"):
        import docx
        from docx.table import Table
        from docx.text.paragraph import Paragraph
        doc, rows = docx.Document(path), []
        for el in doc.element.body.iterchildren():
            if el.tag.endswith("}p"):
                rows += _wrap(Paragraph(el, doc).text)
            elif el.tag.endswith("}tbl"):
                table = Table(el, doc)
                step = 0.84 / max(len(table.columns), 1)
                rows += [[(LEFT + i * step, c.text.strip()) for i, c in enumerate(r.cells)] for r in table.rows]
        return rows
    text = Path(path).read_text(encoding="utf-8-sig")
    return [r for line in text.splitlines() for r in _wrap(line)]


def _wrap(text: str) -> list:
    return [[(LEFT, part)] for part in textwrap.wrap(text, 88)] or [[]]


def _grids(rows: list, page_no: int) -> list:
    """A DOCX table's cells are known exactly, so they need not be guessed from word positions."""
    out, block = [], []
    for i, row in enumerate(rows + [[]]):
        if len(row) > 1:
            y, step = TOP + i * PITCH, 0.84 / len(row)
            block.append([Cell(text, (x, y, x + step, y + HEIGHT)) for x, text in row])
        else:
            if len(block) > 1:
                out.append(Grid(page_no, block, "docx"))
            block = []
    return out


def pages(path: str) -> list:
    rows = _rows(str(path))
    out = []
    for start in range(0, len(rows), PER_PAGE):
        words = []
        for i, row in enumerate(rows[start:start + PER_PAGE]):
            y = TOP + i * PITCH
            for x, text in row:
                for token in nfc(text).split():
                    x1 = min(x + len(token) * CHAR, 0.99)
                    words.append(Word(token, (x, y, x1, y + HEIGHT)))
                    x = x1 + CHAR
        page = PageData(len(out) + 1, "native", words, group_lines(words))
        page.tables = _grids(rows[start:start + PER_PAGE], page.page_no) or Tables.word_table(words, page.page_no)
        out.append(page)
    return out


def render(page: PageData) -> np.ndarray:
    """A BGR picture of the virtual page, so that a value's source can be highlighted."""
    from datagen.fonts import find_font
    im = Image.new("RGB", (W, H), "white")
    draw, fonts = ImageDraw.Draw(im), {}
    for w in page.words:
        script = ("Devanagari" if any("\u0900" <= c <= "\u097f" for c in w.text)
                  else "Gujarati" if any("\u0a80" <= c <= "\u0aff" for c in w.text) else "Latin")
        font = fonts.setdefault(script, ImageFont.truetype(find_font(script), 21))
        x0, y0, x1, _ = w.bbox
        while font.getlength(w.text) > (x1 - x0) * W and font.size > 9:      # keep inside its box
            font = font.font_variant(size=font.size - 1)
        draw.text((x0 * W, y0 * H), w.text, font=font, fill="black")
    return np.array(im)[:, :, ::-1].copy()
