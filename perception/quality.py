"""S1 QUALITY: blur, skew, contrast and size measures for a page image (BGR or gray, uint8)."""
from __future__ import annotations

import cv2
import numpy as np


def _gray(img: np.ndarray) -> np.ndarray:
    return img if img.ndim == 2 else cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)


def blur_score(img: np.ndarray) -> float:
    """Variance of the Laplacian; low = blurry. Scaled by a 1000px width for comparability."""
    g = _gray(img)
    h, w = g.shape
    if w > 1000:
        g = cv2.resize(g, (1000, int(h * 1000 / w)), interpolation=cv2.INTER_AREA)
    return float(cv2.Laplacian(g, cv2.CV_64F).var())


def skew_angle(img: np.ndarray) -> float:
    """Estimated text skew in degrees (positive = text rotated counter-clockwise), within +-20."""
    g = _gray(img)
    h, w = g.shape
    if w > 1000:
        g = cv2.resize(g, (1000, int(h * 1000 / w)), interpolation=cv2.INTER_AREA)
    # adaptive threshold copes with uneven lighting / shadows (phone photos)
    bw = cv2.adaptiveThreshold(g, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY_INV, 41, 14)
    ys, xs = np.nonzero(bw)
    if len(xs) < 500:
        return 0.0
    best, best_score = 0.0, -1.0
    small = cv2.resize(bw, None, fx=0.5, fy=0.5, interpolation=cv2.INTER_AREA)
    sh, sw = small.shape
    for ang in np.arange(-20, 20.01, 0.5):
        M = cv2.getRotationMatrix2D((sw / 2, sh / 2), ang, 1.0)
        r = cv2.warpAffine(small, M, (sw, sh), flags=cv2.INTER_NEAREST)
        proj = r.sum(axis=1).astype(np.float64)
        score = float(np.var(proj))
        if score > best_score:
            best, best_score = float(ang), score
    return best


def contrast_spread(img: np.ndarray) -> float:
    """1st-99th percentile spread of gray levels, 0..255; low = washed out."""
    g = _gray(img)
    lo, hi = np.percentile(g, [1, 99])
    return float(hi - lo)


def is_blank(img: np.ndarray, std_threshold: float = 3.0) -> bool:
    return float(_gray(img).std()) < std_threshold


def measure(img: np.ndarray) -> dict[str, float]:
    h, w = img.shape[:2]
    return {
        "blur": round(blur_score(img), 1),
        "skew_deg": round(skew_angle(img), 1),
        "contrast": round(contrast_spread(img), 1),
        "width_px": float(w),
        "height_px": float(h),
    }
