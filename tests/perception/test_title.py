"""A4: the reference and date lines are never the title."""
from perception.common import Line, PageData, Word
from perception.fields import extract_title


def _page(*texts):
    lines = [Line([Word(t, (0.1, 0.1 + 0.05 * i, 0.9, 0.13 + 0.05 * i))]) for i, t in enumerate(texts)]
    return PageData(1, "native", [], lines)


def test_reference_line_under_the_heading_is_skipped():
    p = _page("NOTICE", "Ref: SVNIT/AC/2026/44", "Date: 10/11/2026", "Mid Semester Examination")
    assert extract_title(p).value == "Mid Semester Examination"


def test_no_title_is_reported_as_missing():
    p = _page("NOTICE", "Ref: SVNIT/AC/2026/44", "Date: 10/11/2026")
    assert extract_title(p).value is None
