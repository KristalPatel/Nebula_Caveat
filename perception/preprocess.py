"""S1b PREPROCESS: input-specific cleaning for scans/photos. The input array is never modified.
Every step is conditional on a measured problem and is recorded, so on/off runs are comparable."""
from __future__ import annotations
import cv2
import numpy as np
from . import quality as Q

DEFAULT_STEPS = ("perspective", "deskew", "denoise", "contrast", "upscale")


def _order_quad(pts: np.ndarray) -> np.ndarray:
    s, d = pts.sum(1), np.diff(pts, axis=1).ravel()
    return np.array([pts[np.argmin(s)], pts[np.argmin(d)], pts[np.argmax(s)], pts[np.argmax(d)]], np.float32)


def find_page_quad(img: np.ndarray):
    """Largest 4-corner contour covering 35-97% of the frame, or None."""
    gray = Q.to_gray(img)
    h, w = gray.shape
    sc = 800.0 / max(h, w)
    small = cv2.resize(gray, None, fx=sc, fy=sc) if sc < 1 else gray
    blur = cv2.GaussianBlur(small, (5, 5), 0)
    edges = cv2.dilate(cv2.Canny(blur, 40, 120), np.ones((3, 3), np.uint8), iterations=2)
    cnts, _ = cv2.findContours(edges, cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE)
    area_img = small.shape[0] * small.shape[1]
    for c in sorted(cnts, key=cv2.contourArea, reverse=True)[:5]:
        a = cv2.contourArea(c)
        if not (0.35 * area_img <= a <= 0.97 * area_img):
            continue
        approx = cv2.approxPolyDP(c, 0.02 * cv2.arcLength(c, True), True)
        if len(approx) == 4 and cv2.isContourConvex(approx):
            return _order_quad(approx.reshape(4, 2).astype(np.float32) / (sc if sc < 1 else 1.0))
    return None


def perspective_correct(img: np.ndarray):
    quad = find_page_quad(img)
    if quad is None:
        return img, False
    tl, tr, br, bl = quad
    w = int(max(np.linalg.norm(br - bl), np.linalg.norm(tr - tl)))
    h = int(max(np.linalg.norm(tr - br), np.linalg.norm(tl - bl)))
    # skip if the page is already essentially a straight rectangle
    if max(abs(tl[0] - bl[0]), abs(tr[0] - br[0]), abs(tl[1] - tr[1]), abs(bl[1] - br[1])) < 0.01 * max(img.shape[:2]):
        return img, False
    dst = np.array([[0, 0], [w - 1, 0], [w - 1, h - 1], [0, h - 1]], np.float32)
    M = cv2.getPerspectiveTransform(quad, dst)
    return cv2.warpPerspective(img, M, (w, h), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE), True


def rotate(img: np.ndarray, angle: float) -> np.ndarray:
    h, w = img.shape[:2]
    M = cv2.getRotationMatrix2D((w / 2, h / 2), angle, 1.0)
    return cv2.warpAffine(img, M, (w, h), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)


def preprocess(img: np.ndarray, steps=DEFAULT_STEPS, quality: dict | None = None):
    """Returns (cleaned_image, applied_steps, quality_after). `img` is left untouched."""
    out = img.copy()
    applied: list[str] = []
    q = quality or Q.measure(out)
    if "perspective" in steps:
        out2, done = perspective_correct(out)
        if done:
            out, applied = out2, applied + ["perspective"]
            q = Q.measure(out)
    if "deskew" in steps and abs(q["skew_deg"]) >= 0.3:
        out = rotate(out, q["skew_deg"])
        applied.append(f"deskew({q['skew_deg']:+.1f})")
    if "upscale" in steps and max(out.shape[:2]) < 1800:
        f = 2.0
        out = cv2.resize(out, None, fx=f, fy=f, interpolation=cv2.INTER_CUBIC)
        applied.append("upscale(x2)")
    if "denoise" in steps and q["noise"] > 3.0:
        out = cv2.fastNlMeansDenoisingColored(out, None, 7, 7, 7, 21) if out.ndim == 3 else cv2.fastNlMeansDenoising(out, None, 7, 7, 21)
        applied.append("denoise")
    if "contrast" in steps and (q["contrast"] < 0.6 or q["uneven_light"] > 0.06):
        g = Q.to_gray(out)
        bg = cv2.medianBlur(g, 41)
        flat = cv2.divide(g, bg, scale=255)            # remove shadows / uneven light
        flat = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8)).apply(flat)
        out = cv2.cvtColor(flat, cv2.COLOR_GRAY2BGR) if img.ndim == 3 else flat
        applied.append("contrast")
    return out, applied, Q.measure(out)


def line_mask(gray: np.ndarray) -> np.ndarray:
    h, w = gray.shape[:2]
    bw = cv2.adaptiveThreshold(gray, 255, cv2.ADAPTIVE_THRESH_MEAN_C, cv2.THRESH_BINARY_INV, 25, 15)
    hk = cv2.getStructuringElement(cv2.MORPH_RECT, (max(w // 18, 30), 1))
    vk = cv2.getStructuringElement(cv2.MORPH_RECT, (1, max(h // 40, 25)))
    m = cv2.bitwise_or(cv2.morphologyEx(bw, cv2.MORPH_OPEN, hk), cv2.morphologyEx(bw, cv2.MORPH_OPEN, vk))
    return cv2.dilate(m, np.ones((5, 5), np.uint8))


def erase_lines(img: np.ndarray):
    """Whiten long table rules so OCR reads the cell text. Used for OCR only; the grid is found on the un-erased image.
    Returns (image, erased_anything)."""
    g = Q.to_gray(img)
    m = line_mask(g)
    if (m > 0).sum() < 0.002 * g.size:
        return img, False
    out = g.copy()
    out[m > 0] = 255
    return cv2.cvtColor(out, cv2.COLOR_GRAY2BGR), True
