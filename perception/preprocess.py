"""S2 CLEAN: image cleaning steps, applied only to COPIES of the page image.

Each step is independent so the 25 Dec experiment can switch them on/off one at a time
and keep a step only if dev-set field accuracy improves (see docs/perception.md).
"""
from __future__ import annotations

import cv2
import numpy as np

from perception.quality import measure, skew_angle

ALL_STEPS = ("flatten", "deskew", "remove_lines", "denoise", "clahe", "upscale")
# Default is a starting guess; the keep-only-if-better experiment overrides it.
DEFAULT_STEPS = ("flatten", "deskew", "remove_lines", "upscale")  # chosen by the 18 Dec keep-only-if-better runs (CLAHE hurt, denoise +0.4pt only)


def to_gray(img: np.ndarray) -> np.ndarray:
    return img.copy() if img.ndim == 2 else cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)


def flatten(g: np.ndarray) -> np.ndarray:
    """Even out lighting: divide by an estimate of the paper background (removes shadows)."""
    h, w = g.shape
    k = max(21, (w // 40) | 1)
    bg = cv2.medianBlur(cv2.dilate(g, np.ones((7, 7), np.uint8)), k)
    return cv2.divide(g, np.maximum(bg, 1), scale=255)


def deskew(g: np.ndarray) -> np.ndarray:
    ang = skew_angle(g)
    if abs(ang) < 0.3:
        return g
    h, w = g.shape
    M = cv2.getRotationMatrix2D((w / 2, h / 2), ang, 1.0)
    return cv2.warpAffine(g, M, (w, h), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)


def remove_lines(g: np.ndarray) -> np.ndarray:
    """Erase long horizontal/vertical ruling lines (table borders) that confuse OCR."""
    h, w = g.shape
    _, bw = cv2.threshold(g, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)
    horiz = cv2.morphologyEx(bw, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_RECT, (max(w // 25, 30), 1)))
    vert = cv2.morphologyEx(bw, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_RECT, (1, max(h // 60, 25))))
    mask = cv2.dilate(cv2.bitwise_or(horiz, vert), np.ones((3, 3), np.uint8))
    out = g.copy()
    out[mask > 0] = int(np.percentile(g, 90))  # paper colour
    return out


def denoise(g: np.ndarray) -> np.ndarray:
    return cv2.fastNlMeansDenoising(g, None, h=8, templateWindowSize=7, searchWindowSize=21)


def clahe(g: np.ndarray) -> np.ndarray:
    return cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8)).apply(g)


def upscale(g: np.ndarray, target_width: int = 2000) -> np.ndarray:
    h, w = g.shape
    if w >= target_width:
        return g
    f = target_width / w
    return cv2.resize(g, None, fx=f, fy=f, interpolation=cv2.INTER_CUBIC)


_FUNCS = {"flatten": flatten, "deskew": deskew, "remove_lines": remove_lines, "denoise": denoise, "clahe": clahe, "upscale": upscale}


def preprocess(img: np.ndarray, steps: tuple[str, ...] = DEFAULT_STEPS) -> tuple[np.ndarray, list[str]]:
    """Return (cleaned gray copy, steps actually applied). The input array is never changed."""
    g = to_gray(img)
    applied: list[str] = []
    for s in steps:
        if s not in _FUNCS:
            raise ValueError(f"unknown preprocessing step: {s}")
        g = _FUNCS[s](g)
        applied.append(s)
    return g, applied


def choose_steps(q: dict[str, float], base: tuple[str, ...] = DEFAULT_STEPS) -> tuple[str, ...]:
    """Quality-driven selection: skip a step the page does not need."""
    out = []
    for s in base:
        if s == "deskew" and abs(q.get("skew_deg", 0)) < 0.5:
            continue
        if s == "clahe" and q.get("contrast", 255) > 170:
            continue
        if s == "flatten" and q.get("contrast", 255) > 190 and abs(q.get("skew_deg", 0)) < 0.5:
            continue  # clean, straight, high-contrast page: nothing to even out
        out.append(s)
    return tuple(out)


__all__ = ["preprocess", "choose_steps", "measure", "ALL_STEPS", "DEFAULT_STEPS"]
