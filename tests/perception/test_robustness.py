"""Empty, corrupted and unsupported inputs must give a clear reason, never a crash and never a guess."""
import numpy as np
import cv2
import pytest
from perception.pipeline import process
from perception.intake import intake, MAX_PAGES


def _w(tmp_path, name, data: bytes):
    p = tmp_path / name
    p.write_bytes(data)
    return p


def _png(tmp_path, name, img):
    p = tmp_path / name
    cv2.imwrite(str(p), img)
    return p


def test_missing_file(tmp_path):
    r = process(tmp_path / "nope.pdf")
    assert not r.supported and "found" in r.unsupported_reason


def test_empty_file(tmp_path):
    r = process(_w(tmp_path, "e.pdf", b""))
    assert not r.supported and "empty" in r.unsupported_reason


def test_exe_renamed_pdf(tmp_path):
    r = process(_w(tmp_path, "x.pdf", b"MZ\x90\x00" + b"\x00" * 200))
    assert not r.supported and "not supported" in r.unsupported_reason


def test_truncated_pdf(tmp_path):
    r = process(_w(tmp_path, "t.pdf", b"%PDF-1.4\n1 0 obj\n<< /Type /Catalog"))
    assert not r.supported and "damaged" in r.unsupported_reason


def test_damaged_png(tmp_path):
    r = process(_w(tmp_path, "d.png", b"\x89PNG\r\n\x1a\n" + b"junk" * 50))
    assert not r.supported and "damaged" in r.unsupported_reason


def test_blank_page(tmp_path):
    r = process(_png(tmp_path, "blank.png", np.full((1200, 900, 3), 255, np.uint8)))
    assert not r.supported and r.unsupported_reason


def _text_image(tmp_path, lines):
    from PIL import Image, ImageDraw, ImageFont
    from datagen.fonts import find_font
    im = Image.new("RGB", (1200, 1400), "white")
    d, font = ImageDraw.Draw(im), ImageFont.truetype(find_font("Latin"), 34)
    for i, t in enumerate(lines):
        d.text((80, 100 + 80 * i), t, font=font, fill="black")
    p = tmp_path / "t.png"
    im.save(p)
    return process(p, use_cache=False)


def test_receipt_is_read(tmp_path):
    r = _text_image(tmp_path, ["CITY STORES", "Bill No 4471", "Rice 2 120.00", "Oil 1 180.00", "Subtotal 300.00",
                               "GST 54.00", "Total Amount 354.00", "Paid by cash"])
    assert r.supported and r.doc_type == "receipt" and not r.events
    values = {f.name: f.value for f in r.fields}
    assert (values["item_1_amount"], values["item_2_amount"], values["subtotal"], values["tax"], values["total"]) == \
        ("120.00", "180.00", "300.00", "54.00", "354.00")


def test_poster_is_rejected(tmp_path):
    r = _text_image(tmp_path, ["CULTURAL NIGHT", "Music, dance and food", "Come with your friends"])
    assert not r.supported and "does not look like" in r.unsupported_reason


def test_too_many_pages(tmp_path):
    from reportlab.pdfgen import canvas
    p = tmp_path / "long.pdf"
    c = canvas.Canvas(str(p))
    for i in range(MAX_PAGES + 5):
        c.drawString(100, 700, f"page {i}")
        c.showPage()
    c.save()
    r = process(p)
    assert not r.supported and "pages" in r.unsupported_reason


def test_password_protected_pdf(tmp_path):
    from reportlab.pdfgen import canvas
    from reportlab.lib.pdfencrypt import StandardEncryption
    p = tmp_path / "locked.pdf"
    c = canvas.Canvas(str(p), encrypt=StandardEncryption("secret", canPrint=0))
    c.drawString(100, 700, "locked")
    c.save()
    r = process(p)
    assert not r.supported and "password" in r.unsupported_reason


def test_intake_hash_is_stable(tmp_path):
    p = _w(tmp_path, "a.png", cv2.imencode(".png", np.zeros((10, 10, 3), np.uint8))[1].tobytes())
    assert intake(p).sha256 == intake(p).sha256 and len(intake(p).sha256) == 64
