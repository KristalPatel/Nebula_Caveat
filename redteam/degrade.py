"""Realistic degradations for synthetic test data (blur, noise, rotation, shadow, JPEG).

All functions take and return a BGR uint8 numpy array and use a seeded RNG, so the same
seed always gives the same noisy file.
"""
from __future__ import annotations

import cv2
import numpy as np


def rotate(img, deg: float):
    h, w = img.shape[:2]
    M = cv2.getRotationMatrix2D((w / 2, h / 2), deg, 1.0)
    return cv2.warpAffine(img, M, (w, h), flags=cv2.INTER_LINEAR, borderValue=(235, 235, 235))


def blur(img, k: int = 5):
    k = k | 1
    return cv2.GaussianBlur(img, (k, k), 0)


def gaussian_noise(img, sigma: float = 12, seed: int = 0):
    rng = np.random.default_rng(seed)
    n = rng.normal(0, sigma, img.shape)
    return np.clip(img.astype(np.float32) + n, 0, 255).astype(np.uint8)


def low_contrast(img, factor: float = 0.55):
    f = img.astype(np.float32)
    return np.clip((f - 128) * factor + 150, 0, 255).astype(np.uint8)


def shadow(img, strength: float = 0.45):
    h, w = img.shape[:2]
    grad = np.linspace(1.0 - strength, 1.0, w, dtype=np.float32)[None, :, None]
    return np.clip(img.astype(np.float32) * grad, 0, 255).astype(np.uint8)


def jpeg(img, quality: int = 35):
    ok, buf = cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, quality])
    return cv2.imdecode(buf, cv2.IMREAD_COLOR)


def downscale(img, factor: float = 0.5):
    h, w = img.shape[:2]
    small = cv2.resize(img, None, fx=factor, fy=factor, interpolation=cv2.INTER_AREA)
    return small


def scan_effect(img, seed: int = 0):
    """Mild flatbed-scan look: slight noise, tiny rotation, JPEG."""
    return jpeg(gaussian_noise(rotate(img, 0.6), 6, seed), 70)


def phone_photo(img, seed: int = 0, angle: float = 4.0):
    """Hand-held photo: rotation, uneven light, low contrast, blur, noise, heavy JPEG."""
    x = downscale(img, 0.6)
    x = rotate(x, angle)
    x = shadow(x, 0.4)
    x = low_contrast(x, 0.7)
    x = blur(x, 3)
    x = gaussian_noise(x, 9, seed)
    return jpeg(x, 40)
