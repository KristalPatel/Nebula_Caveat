"""S0 INTAKE: type, size, pages, SHA-256, rejects. Never raises: returns a reason instead."""
from __future__ import annotations
import hashlib
import zipfile
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

MAX_BYTES = 10 * 1024 * 1024
MAX_PAGES = 15
MAX_PIXELS = 60_000_000


@dataclass
class IntakeResult:
    ok: bool
    sha256: str = ""
    kind: Optional[str] = None      # pdf | image | text | docx
    pages: int = 0
    size: int = 0
    reason: Optional[str] = None
    warning: Optional[str] = None


def sha256_of(path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _sniff(head: bytes) -> Optional[str]:
    if head.startswith(b"%PDF"):
        return "pdf"
    if head.startswith(b"\x89PNG\r\n\x1a\n") or head.startswith(b"\xff\xd8\xff"):
        return "image"
    if head[:4] == b"RIFF" and head[8:12] == b"WEBP":
        return "image"
    return None


def _typed_kind(p: Path, head: bytes) -> Optional[str]:
    """DOCX and TXT are accepted only when both the name and the content fit."""
    ext = p.suffix.lower()
    if ext == ".docx" and head.startswith(b"PK"):
        try:
            with zipfile.ZipFile(p) as z:
                fits = "word/document.xml" in z.namelist() and sum(i.file_size for i in z.infolist()) <= 5 * MAX_BYTES
            return "docx" if fits else None
        except zipfile.BadZipFile:
            return None
    if ext == ".txt":
        data = p.read_bytes()
        try:
            data.decode("utf-8-sig")
        except UnicodeDecodeError:
            return None
        return None if b"\0" in data else "text"
    return None


def intake(path) -> IntakeResult:
    p = Path(str(path))
    if not p.exists() or not p.is_file():
        return IntakeResult(False, reason="The file could not be found.")
    size = p.stat().st_size
    if size == 0:
        return IntakeResult(False, size=0, reason="This file is empty.")
    sha = sha256_of(p)
    if size > MAX_BYTES:
        return IntakeResult(False, sha, size=size,
                            reason=f"This file is {size / 1e6:.1f} MB; the limit is {MAX_BYTES // 2**20} MB.")
    with open(p, "rb") as f:
        head = f.read(16)
    kind = _sniff(head)
    typed = _typed_kind(p, head)
    if kind is None and typed:
        return IntakeResult(True, sha, typed, 1, size)
    if kind is None:
        what = "a program file" if head[:2] == b"MZ" else "not a PDF, PNG, JPG, DOCX or TXT"
        return IntakeResult(False, sha, size=size,
                            reason=f"This file type is not supported ({what}). Please upload a PDF, PNG, JPG, DOCX or TXT.")
    ext = p.suffix.lower()
    warn = None
    expected = {"pdf": {".pdf"}, "image": {".png", ".jpg", ".jpeg", ".webp"}}[kind]
    if ext not in expected:
        warn = f"The file name ends in {ext or 'nothing'} but the content is a {kind}; read by content."
    if kind == "pdf":
        import pypdfium2 as pdfium
        try:
            doc = pdfium.PdfDocument(str(p))
            n = len(doc)
            doc.close()
        except Exception as e:  # noqa: BLE001
            msg = str(e).lower()
            if "password" in msg:
                return IntakeResult(False, sha, "pdf", size=size,
                                    reason="This PDF is password-protected, so it cannot be read.")
            return IntakeResult(False, sha, "pdf", size=size,
                                reason="This PDF is damaged and cannot be opened.")
        if n == 0:
            return IntakeResult(False, sha, "pdf", 0, size, "This PDF has no pages.")
        if n > MAX_PAGES:
            return IntakeResult(False, sha, "pdf", n, size,
                                f"This PDF has {n} pages; the limit is {MAX_PAGES}.")
        return IntakeResult(True, sha, "pdf", n, size, warning=warn)
    from PIL import Image
    try:
        with Image.open(p) as im:
            im.verify()
        with Image.open(p) as im:
            w, h = im.size
    except Exception:  # noqa: BLE001
        return IntakeResult(False, sha, "image", size=size, reason="This image is damaged and cannot be opened.")
    if w * h > MAX_PIXELS:
        return IntakeResult(False, sha, "image", 1, size, "This image is too large to process.")
    return IntakeResult(True, sha, "image", 1, size, warning=warn)
