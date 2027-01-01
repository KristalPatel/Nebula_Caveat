"""RapidOCR (PP-OCRv6 models run with ONNX, bundled in the package, so it works offline).
Returns the same Word objects as ocr.py, so tables, fields and rules do not care which engine read the page."""
from __future__ import annotations
import numpy as np
from .common import Word

_engine = None


def available() -> bool:
    try:
        import onnxruntime  # noqa: F401
        import rapidocr     # noqa: F401
        return True
    except ImportError:
        return False


def _get():
    """Loading the models takes a moment, so do it once and reuse them."""
    global _engine
    if _engine is None:
        from rapidocr import RapidOCR
        _engine = RapidOCR(params={"Global.log_level": "error"})
    return _engine


def ocr_image(img: np.ndarray) -> list:
    result = _get()(img, use_det=True, use_cls=True, use_rec=True)   # the engine remembers flags, so set all
    if result.boxes is None or not result.txts:
        return []
    H, W = img.shape[:2]
    words = []
    for box, text, conf in zip(result.boxes, result.txts, result.scores):
        tilt = abs(np.degrees(np.arctan2(float(box[1][1] - box[0][1]), float(box[1][0] - box[0][0]))))
        if 20 < tilt < 70 and len(text) > 3:      # diagonal stock watermarks jumble the real lines
            continue
        x0, x1 = float(box[:, 0].min()), float(box[:, 0].max())
        y0, y1 = float(box[:, 1].min()), float(box[:, 1].max())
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


def straighten(img: np.ndarray):
    """Turn the page so its text lines are level, using the angles of the detected text boxes.
    Works for steep tilts on any background. Returns (image, angle in degrees)."""
    import cv2
    result = _get()(img, use_det=True, use_cls=False, use_rec=False)
    boxes = getattr(result, "boxes", None)
    if boxes is None or len(boxes) < 3:
        return img, 0.0
    angles = []
    for b in boxes:
        dx, dy = float(b[1][0] - b[0][0]), float(b[1][1] - b[0][1])
        if np.hypot(dx, dy) > 3 * np.hypot(*(b[3] - b[0])):      # only long boxes give a reliable angle
            angles.append(np.degrees(np.arctan2(dy, dx)))
    if len(angles) < 3:
        return img, 0.0
    angle = float(np.median(angles))
    if not 6.0 <= abs(angle) <= 45.0:      # small tilts are handled better by the normal deskew
        return img, 0.0
    h, w = img.shape[:2]
    M = cv2.getRotationMatrix2D((w / 2, h / 2), angle, 1.0)
    c, s = abs(M[0, 0]), abs(M[0, 1])
    nw, nh = int(h * s + w * c), int(h * c + w * s)
    M[0, 2] += (nw - w) / 2
    M[1, 2] += (nh - h) / 2
    return cv2.warpAffine(img, M, (nw, nh), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE), round(angle, 1)
