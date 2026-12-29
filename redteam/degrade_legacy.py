"""Image degradations for realistic noise and for the Break-It attacks.
All functions take and return a BGR uint8 numpy array and never touch the input in place."""
from __future__ import annotations
import cv2
import numpy as np


def rotate(img, angle, fill=255):
    h, w = img.shape[:2]
    M = cv2.getRotationMatrix2D((w / 2, h / 2), angle, 1.0)
    return cv2.warpAffine(img, M, (w, h), flags=cv2.INTER_LINEAR, borderValue=(fill, fill, fill))


def blur(img, k=5):
    return cv2.GaussianBlur(img, (k | 1, k | 1), 0)


def noise(img, sigma=12, seed=0):
    rng = np.random.default_rng(seed)
    n = rng.normal(0, sigma, img.shape)
    return np.clip(img.astype(np.float32) + n, 0, 255).astype(np.uint8)


def speckle(img, amount=0.004, seed=0):
    rng = np.random.default_rng(seed)
    out = img.copy()
    m = rng.random(img.shape[:2])
    out[m < amount / 2] = 0
    out[m > 1 - amount / 2] = 255
    return out


def low_contrast(img, factor=0.45, brightness=95):
    return np.clip(img.astype(np.float32) * factor + brightness, 0, 255).astype(np.uint8)


def shadow(img, strength=0.45, seed=0):
    h, w = img.shape[:2]
    xs = np.linspace(0, 1, w)[None, :]
    ys = np.linspace(0, 1, h)[:, None]
    g = 1 - strength * np.clip(0.2 + 0.9 * xs + 0.5 * ys - 0.6, 0, 1)
    g = cv2.GaussianBlur(g.astype(np.float32), (0, 0), 40)
    return np.clip(img.astype(np.float32) * g[..., None], 0, 255).astype(np.uint8)


def jpeg(img, quality=35):
    ok, enc = cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, quality])
    return cv2.imdecode(enc, cv2.IMREAD_COLOR)


def stamp(img, text="RECEIVED", pos=(0.62, 0.12), seed=0):
    out = img.copy()
    h, w = out.shape[:2]
    c = (int(w * pos[0]), int(h * pos[1]))
    cv2.ellipse(out, c, (int(w * 0.11), int(w * 0.05)), -12, 0, 360, (60, 60, 200), 5)
    cv2.putText(out, text, (c[0] - int(w * 0.085), c[1] + 10), cv2.FONT_HERSHEY_SIMPLEX, 1.3, (60, 60, 200), 3)
    return out


def crop(img, left=0.0, top=0.0, right=0.0, bottom=0.0):
    h, w = img.shape[:2]
    return img[int(h * top): h - int(h * bottom), int(w * left): w - int(w * right)].copy()


def photo_perspective(img, bg=(70, 80, 90), margin=0.08, tilt=0.05, seed=0):
    """Place the page on a darker desk and tilt it like a phone photo."""
    h, w = img.shape[:2]
    mh, mw = int(h * margin), int(w * margin)
    canvas = np.full((h + 2 * mh, w + 2 * mw, 3), bg, np.uint8)
    rng = np.random.default_rng(seed)
    src = np.float32([[0, 0], [w, 0], [w, h], [0, h]])
    j = lambda a: float(a * rng.uniform(0.5, 1.0))  # noqa: E731
    dst = np.float32([[mw + j(tilt * w), mh + j(tilt * h * 0.3)],
                      [mw + w - j(tilt * w * 0.4), mh + j(tilt * h * 0.1)],
                      [mw + w - j(tilt * w * 0.2), mh + h - j(tilt * h * 0.3)],
                      [mw + j(tilt * w * 0.3), mh + h - j(tilt * h * 0.1)]])
    M = cv2.getPerspectiveTransform(src, dst)
    warped = cv2.warpPerspective(img, M, (canvas.shape[1], canvas.shape[0]), borderValue=bg)
    mask = cv2.warpPerspective(np.full((h, w), 255, np.uint8), M, (canvas.shape[1], canvas.shape[0]))
    canvas[mask > 0] = warped[mask > 0]
    return canvas
