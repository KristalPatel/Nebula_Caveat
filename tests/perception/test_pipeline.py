import json
import shutil
from pathlib import Path

import numpy as np
import pytest

from bench.quick_eval import compare
from datagen.build_dev_set import build
from perception.pipeline import process
from perception.preprocess import preprocess

HAVE_TESS = shutil.which("tesseract") is not None


@pytest.fixture(scope="module")
def dev(tmp_path_factory):
    out = tmp_path_factory.mktemp("dev")
    build(out)
    return out


def _check(dev, stem, expect_all=True):
    label = json.loads((dev / f"{stem}.label.json").read_text(encoding="utf-8"))
    res = process(dev / label["file"])
    ok, tot, errs = compare(label, res)
    assert ok == tot, errs
    return res


@pytest.mark.parametrize("stem", [
    "dev_a_01_clean_en_timetable", "dev_a_02_corr_date_en", "dev_a_03_missing_venue_en",
    "dev_a_06_hi_timetable", "dev_a_07_gu_timetable", "dev_a_09_merged_dates_en",
    "dev_a_10_year_defect_en", "dev_a_11_deadline_en"])
def test_digital_documents_extract_exactly(dev, stem):
    res = _check(dev, stem)
    assert res.engine == "native"


def test_missing_cell_is_missing_not_guessed(dev):
    res = process(dev / "dev_a_03_missing_venue_en.pdf")
    ev = [e for e in res.events if e.course_code.value == "MA201"][0]
    assert ev.venue.state.value == "missing" and ev.venue.value is None


def test_year_is_not_copied_from_issue_date(dev):
    res = process(dev / "dev_a_10_year_defect_en.pdf")
    assert all(e.date.value.startswith("2024-") for e in res.events)  # printed 2024, issue date is 2025


def test_merged_date_is_carried_with_lower_confidence(dev):
    res = process(dev / "dev_a_09_merged_dates_en.pdf")
    first, second = res.events[0], res.events[1]
    assert second.date.value == first.date.value
    assert second.date.confidence < first.date.confidence


@pytest.mark.skipif(not HAVE_TESS, reason="Tesseract not installed")
def test_scan_needs_preprocessing(dev):
    off = process(dev / "dev_a_04_scan_en.pdf", preprocess=False)
    on = process(dev / "dev_a_04_scan_en.pdf", preprocess=True)
    label = json.loads((dev / "dev_a_04_scan_en.label.json").read_text(encoding="utf-8"))
    assert compare(label, on)[0] > compare(label, off)[0]


def test_preprocess_never_modifies_input():
    img = (np.random.default_rng(0).integers(0, 255, (300, 200, 3))).astype(np.uint8)
    before = img.copy()
    preprocess(img)
    assert np.array_equal(img, before)


def test_bad_inputs_return_reason_not_exception(tmp_path):
    for name, data in [("empty.pdf", b""), ("prog.pdf", b"MZ" + b"\0" * 50), ("x.bin", b"hello world")]:
        f = tmp_path / name
        f.write_bytes(data)
        r = process(f)
        assert r.supported is False and r.unsupported_reason
    r = process(tmp_path / "missing.pdf")
    assert r.supported is False


@pytest.mark.skipif(not HAVE_TESS, reason="Tesseract not installed")
def test_blank_and_receipt_are_unsupported(tmp_path):
    from PIL import Image, ImageDraw
    Image.new("RGB", (800, 1000), "white").save(tmp_path / "blank.png")
    assert process(tmp_path / "blank.png").supported is False
    im = Image.new("RGB", (1000, 600), "white")
    d = ImageDraw.Draw(im)
    d.text((50, 50), "CAFE RECEIPT   Subtotal 120.00   GST 6.00   Total amount 126.00", fill="black")
    im = im.resize((2000, 1200))
    im.save(tmp_path / "receipt.png")
    r = process(tmp_path / "receipt.png")
    assert r.supported is False
