"""Redact a real notice before it is committed: black out e-mails, phone numbers, long digit strings (roll numbers)
and any words you list. Originals stay in data/raw/ (never committed).
    python -m datagen.redact in.png out.png --also "Dr. Name Here" "Another Name"
Always LOOK at the output before committing; OCR can miss text."""
from __future__ import annotations
import argparse
import re
import cv2
from perception import ocr as OCR
from perception.pipeline import _read_image

PATTERNS = [re.compile(p) for p in (r"[\w.+-]+@[\w-]+\.[\w.-]+", r"\+?\d[\d\s\-]{8,}\d", r"\b\d{8,}\b", r"\b[0-9][A-Z]{1,3}\d{5,}\b")]


def redact_image(img, extra=()):
    H, W = img.shape[:2]
    words = OCR.ocr_image(img, "eng", 6, False)
    out, n = img.copy(), 0
    extra_l = [e.lower() for e in extra]
    toks = [w.text.lower() for w in words]
    for i, w in enumerate(words):
        hit = any(p.search(w.text) for p in PATTERNS)
        for e in extra_l:
            parts = e.split()
            if parts and toks[i:i + len(parts)] == parts:
                for j in range(len(parts)):
                    x0, y0, x1, y1 = words[i + j].bbox
                    cv2.rectangle(out, (int(x0 * W) - 3, int(y0 * H) - 3), (int(x1 * W) + 3, int(y1 * H) + 3), (0, 0, 0), -1)
                    n += 1
        if hit:
            x0, y0, x1, y1 = w.bbox
            cv2.rectangle(out, (int(x0 * W) - 3, int(y0 * H) - 3), (int(x1 * W) + 3, int(y1 * H) + 3), (0, 0, 0), -1)
            n += 1
    return out, n


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("src")
    ap.add_argument("dst")
    ap.add_argument("--also", nargs="*", default=[])
    a = ap.parse_args()
    img, n = redact_image(_read_image(a.src), a.also)
    cv2.imwrite(a.dst, img)
    print(f"blacked out {n} items -> {a.dst}. Check it by eye before committing.")
