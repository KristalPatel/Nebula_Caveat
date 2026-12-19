"""S1 QUALITY: blur, skew, contrast, size. All numbers are measured, none guessed."""
from __future__ import annotations
import cv2
import numpy as np


def to_gray(img: np.ndarray) -> np.ndarray:
    return img if img.ndim == 2 else cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)


def estimate_skew(gray: np.ndarray, max_angle: float = 12.0) -> float:
    """Angle in degrees to rotate the image (cv2 convention, + = counter-clockwise)
    so that text lines become horizontal. Projection-profile search."""
    h, w = gray.shape[:2]
    scale = 900.0 / max(h, w) if max(h, w) > 900 else 1.0
    small = cv2.resize(gray, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA) if scale < 1 else gray
    _, bw = cv2.threshold(small, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)
    if bw.sum() == 0:
        return 0.0
    hh, ww = bw.shape
    centre = (ww / 2, hh / 2)

    def score(angle: float) -> float:
        M = cv2.getRotationMatrix2D(centre, angle, 1.0)
        r = cv2.warpAffine(bw, M, (ww, hh), flags=cv2.INTER_NEAREST)
        prof = r.sum(axis=1).astype(np.float64)
        return float(np.sum(np.diff(prof) ** 2))

    coarse = np.arange(-max_angle, max_angle + 0.01, 0.5)
    best = max(coarse, key=score)
    fine = np.arange(best - 0.5, best + 0.51, 0.1)
    return round(float(max(fine, key=score)), 2)


def measure(img: np.ndarray) -> dict:
    gray = to_gray(img)
    h, w = gray.shape[:2]
    lap = float(cv2.Laplacian(gray, cv2.CV_64F).var())
    thr, _ = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    fg, bgp = gray[gray < thr], gray[gray >= thr]
    contrast = float((bgp.mean() - fg.mean()) / 255.0) if fg.size and bgp.size else 0.0
    # noise: spread of the high-pass residual over background pixels only (text edges excluded)
    resid = gray.astype(np.float32) - cv2.GaussianBlur(gray, (0, 0), 1.5).astype(np.float32)
    noise = float(resid[(gray >= thr)].std()) if bgp.size else 0.0
    # uneven lighting: spread of block means of the background
    bg = cv2.resize(cv2.medianBlur(gray, 31), (8, 8), interpolation=cv2.INTER_AREA)
    uneven = float(bg.std() / 255.0)
    return {"width_px": float(w), "height_px": float(h), "blur_laplacian_var": round(lap, 1),
            "skew_deg": estimate_skew(gray), "contrast": round(contrast, 3),
            "noise": round(noise, 2), "uneven_light": round(uneven, 3)}
