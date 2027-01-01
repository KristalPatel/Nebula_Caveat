"""RapidOCR (PaddleOCR models run with ONNX). Returns the same Word objects as ocr.py,
so tables, fields and rules do not need to know which engine read the page."""
from __future__ import annotations
import numpy as np
from .common import Word

_engine = None


def available() -> bool:
    try:
        import rapidocr_onnxruntime  # noqa: F401
        return True
    except ImportError:
        return False


def _get():
    """Loading the models takes a moment, so do it once and reuse them."""
    global _engine
    if _engine is None:
        from rapidocr_onnxruntime import RapidOCR
        _engine = RapidOCR()
    return _engine


def ocr_image(img: np.ndarray) -> list:
    result, _ = _get()(img)
    H, W = img.shape[:2]
    words = []
    for box, text, conf in result or []:
        xs, ys = [p[0] for p in box], [p[1] for p in box]
        x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
        # RapidOCR returns phrases; the rest of the pipeline expects single words.
        # Share the phrase's width between its words according to their length.
        step = (x1 - x0) / max(len(text), 1)
        pos = 0
        for part in text.split():
            start = text.index(part, pos)
            pos = start + len(part)
            words.append(Word(part, (max(x0 + start * step, 0) / W, max(y0, 0) / H,
                                     min(x0 + pos * step, W) / W, min(y1, H) / H), round(float(conf), 3)))
    return words
