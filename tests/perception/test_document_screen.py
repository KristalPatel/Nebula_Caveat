from streamlit.testing.v1 import AppTest

from app.pages.document import highlight, rows, status
from perception.pipeline import page_images, process

SAMPLE = "data/dev/a/A13.png"


def test_values_have_a_status_and_a_source_box():
    r = process(SAMPLE)
    values = dict(rows(r))
    assert values["total"].value == "30500"
    assert status(values["total"]) in ("✅ ok", "⚠️ check")
    img = page_images(SAMPLE)[1]
    assert highlight(img, values["total"].evidence.bbox).shape == img.shape


def test_screen_opens_without_a_file():
    at = AppTest.from_file("../../app/pages/document.py").run()
    assert not at.exception
