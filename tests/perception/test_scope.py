import shutil
import pytest
from PIL import Image, ImageDraw, ImageFont
from perception.pipeline import process

pytestmark = pytest.mark.skipif(shutil.which("tesseract") is None, reason="Tesseract not installed")


def test_hostel_notice_is_out_of_scope(tmp_path):
    im = Image.new("RGB", (1700, 600), "white")
    d = ImageDraw.Draw(im)
    f = ImageFont.load_default(size=40)
    d.text((50, 60), "HOSTEL SECTION   Date: 21-09-2026", fill="black", font=f)
    d.text((50, 160), "NOTICE: ONLINE MESS CHANGE FACILITY FOR HOSTEL INMATES", fill="black", font=f)
    d.text((50, 260), "Interested inmates may change mess on 24th of every month.", fill="black", font=f)
    im.save(tmp_path / "hostel.png")
    r = process(tmp_path / "hostel.png")
    assert r.supported is False and "non-academic" in r.unsupported_reason
