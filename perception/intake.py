"""S0 INTAKE: file type, size, pages, SHA-256, rejects with a plain-language reason.

The original file is never modified. Same hash = duplicate (the caller decides).
"""
from __future__ import annotations

import hashlib
import io
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

MAX_BYTES = 10 * 1024 * 1024
MAX_PAGES = 15
MAX_PIXELS = 60_000_000


@dataclass
class Intake:
    ok: bool
    sha256: str = ""
    kind: Optional[str] = None  # "pdf" | "image"
    pages: int = 0
    size: int = 0
    reason: Optional[str] = None
    warning: Optional[str] = None


def sha256_file(path: str | Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def sha256_of(path: str | Path) -> str:
    """Backward-compatible name used by the original orchestrator."""
    return sha256_file(path)


def _sniff(head: bytes) -> Optional[str]:
    if head.startswith(b"%PDF"):
        return "pdf"
    if head.startswith(b"\x89PNG\r\n\x1a\n") or head.startswith(b"\xff\xd8\xff"):
        return "image"
    if head.startswith(b"MZ"):
        return "exe"
    return None


def inspect(path: str | Path) -> Intake:
    p = Path(path)
    if not p.is_file():
        return Intake(False, reason="File not found. Please choose the file again.")
    size = p.stat().st_size
    if size == 0:
        return Intake(False, size=0, reason="The file is empty.")
    digest = sha256_file(p)
    if size > MAX_BYTES:
        return Intake(False, digest, size=size, reason=f"The file is larger than {MAX_BYTES // (1024 * 1024)} MB. Please upload a smaller scan.")
    with open(p, "rb") as f:
        head = f.read(16)
    kind = _sniff(head)
    if kind == "exe":
        return Intake(False, digest, size=size, reason="This is a program file and is not supported. Please upload a PDF, PNG or JPG.")
    if kind is None:
        return Intake(False, digest, size=size, reason="Unsupported file type (not supported). Please upload a PDF, PNG or JPG.")

    ext = p.suffix.lower()
    expected = {"pdf": {".pdf"}, "image": {".png", ".jpg", ".jpeg"}}[kind]
    warning = None
    if ext not in expected:
        warning = f"Extension mismatch: {ext or 'no extension'} for {kind} content."

    if kind == "image":
        try:
            from PIL import Image

            with Image.open(p) as im:
                width, height = im.size
                im.verify()
        except Exception:
            return Intake(False, digest, "image", size=size, reason="The image is corrupt and cannot be opened.")
        if width * height > MAX_PIXELS:
            return Intake(False, digest, "image", 1, size, "This image is too large to process.")
        return Intake(True, digest, "image", 1, size, warning=warning)
    # PDF
    try:
        import pypdfium2 as pdfium

        pdf = pdfium.PdfDocument(str(p))
        n = len(pdf)
        pdf.close()
    except Exception as e:  # noqa: BLE001
        msg = str(e).lower()
        if "password" in msg:
            return Intake(False, digest, "pdf", size=size, reason="The PDF is password-protected. Please upload an unlocked copy.")
        return Intake(False, digest, "pdf", size=size, reason="The PDF is damaged or corrupt and cannot be opened.")
    if n == 0:
        return Intake(False, digest, "pdf", 0, size, "The PDF has no pages.")
    if n > MAX_PAGES:
        return Intake(False, digest, "pdf", n, size, f"The PDF has {n} pages; the limit is {MAX_PAGES}.")
    return Intake(True, digest, "pdf", n, size, warning=warning)


def intake(path: str | Path) -> Intake:
    """Backward-compatible name used by the original baseline extractor."""
    return inspect(path)
