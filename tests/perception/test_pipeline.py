"""End-to-end on generated fictional notices (native PDFs are fast and exact; scans need Tesseract)."""
import shutil
import numpy as np
import pytest
from datagen import dev_set
from perception.pipeline import process
from perception import preprocess as PP, quality as Q

needs_tess = pytest.mark.skipif(shutil.which("tesseract") is None, reason="Tesseract not installed")


@pytest.fixture(scope="module")
def dev(tmp_path_factory):
    d = tmp_path_factory.mktemp("dev")
    dev_set.build(str(d))
    return d


def test_native_timetable_exact(dev):
    r = process(dev / "A01.pdf")
    assert r.supported and r.engine == "native" and r.language == "en"
    assert r.ref_no.value == "SVNIT/Acad/EndSem/214/2026-27" and r.issue_date.value == "2026-10-26"
    assert len(r.events) == 6
    e = r.events[1]
    assert (e.course_code.value, e.date.value, e.weekday_printed.value, e.start.value, e.end.value, e.venue.value) == \
        ("CS201", "2026-11-25", "WED", "10:00", "13:00", "LH-101")
    assert e.date.evidence and e.date.confidence >= 0.9 and e.date.confidence_reason


def test_corrigendum_claim(dev):
    r = process(dev / "A02.pdf")
    assert len(r.claims) == 1
    c = r.claims[0]
    assert (c.kind, c.target_ref, str(c.target_date), c.field, c.old_value, c.new_value) == \
        ("CORRECTS", "SVNIT/Acad/EndSem/214/2026-27", "2026-10-26", "venue", "LH-101", "LH-204")


def test_year_typo_is_kept_as_printed(dev):
    r = process(dev / "A08.pdf")
    assert [e.date.value for e in r.events][1] == "2025-11-25" and r.events[1].weekday_printed.value == "WED"


def test_deadline_event(dev):
    r = process(dev / "A04.pdf")
    assert [(e.activity, e.date.value) for e in r.events] == [("DEADLINE", "2026-11-05")]


def test_preprocess_never_modifies_input():
    img = (np.random.default_rng(0).random((600, 500, 3)) * 255).astype(np.uint8)
    before = img.copy()
    out, steps, _ = PP.preprocess(img)
    assert np.array_equal(img, before)


@needs_tess
def test_scan_with_preprocessing_reads_table(dev):
    r = process(dev / "A05.png", preprocess=True)
    assert [e.course_code.value for e in r.events] == ["CS301", "CS303", "CS305", "CS307"]
    assert any(w.startswith("preprocessing applied") for w in r.warnings)


@needs_tess
def test_merged_date_cells_are_carried_down_and_flagged(dev):
    r = process(dev / "A07.png", preprocess=True)
    assert [e.date.value for e in r.events] == ["2026-11-24", "2026-11-24", "2026-11-26", "2026-11-26"]
    assert r.events[1].date.confidence < r.events[0].date.confidence      # inferred cell scores lower
    assert "merged" in r.events[1].date.confidence_reason


@needs_tess
def test_skew_is_measured():
    from datagen.make_notice import render_page_image
    from redteam import degrade as D
    spec = dev_set.SPECS[0]
    img = render_page_image(spec)
    assert abs(Q.measure(img)["skew_deg"]) < 0.3
    assert abs(abs(Q.measure(D.rotate(img, 3.0))["skew_deg"]) - 3.0) < 0.5
