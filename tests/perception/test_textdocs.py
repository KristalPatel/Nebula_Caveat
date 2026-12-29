import docx

from app.pages.document import plain
from perception.pipeline import page_images, process

NOTICE = """NOTICE
Internship Opportunity
Date: 12/11/2026

Company: Northwind Labs
Stipend: Rs 25000 per month

Apply by 28 November 2026 through the portal.
"""


def _values(r):
    return {f.name: f.value for f in r.fields}, [e.date.value for e in r.events]


def test_txt_notice_is_read(tmp_path):
    p = tmp_path / "n.txt"
    p.write_text(NOTICE, encoding="utf-8")
    r = process(p)
    assert r.doc_type == "internship" and r.engine == "native"
    assert _values(r) == ({"company": "Northwind Labs", "stipend": "25000"}, ["2026-11-28"])
    assert page_images(p)[1].shape[2] == 3


def test_docx_notice_with_a_table_is_read(tmp_path):
    d = docx.Document()
    for line in ("NOTICE", "End Semester Examination Time Table", "Date: 26/10/2026"):
        d.add_paragraph(line)
    t = d.add_table(rows=2, cols=4)
    for r, cells in enumerate((("Date", "Course Code", "Time", "Venue"),
                               ("23.11.2026", "MA201", "10:00 - 13:00", "LH-101"))):
        for c, text in enumerate(cells):
            t.cell(r, c).text = text
    p = tmp_path / "t.docx"
    d.save(p)
    (e,) = process(p).events
    assert (e.date.value, e.course_code.value, e.start.value, e.venue.value) == \
        ("2026-11-23", "MA201", "10:00", "LH-101")


def test_binary_named_txt_is_refused(tmp_path):
    p = tmp_path / "x.txt"
    p.write_bytes(b"MZ\x00\x01\x02")
    assert not process(p).supported


def test_review_messages_lose_their_codes():
    assert plain("FIELD_MISSING: c29e6eb9:E1 audience is incomplete") == "Audience is incomplete"
    assert plain("WARNING_RULE_FAILED: R08: Reference number: absent") == "Reference number: absent"
