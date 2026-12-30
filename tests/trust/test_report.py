from reportlab.pdfgen import canvas

from trust import report


def _build(tmp_path, rows):
    path = tmp_path / "n.pdf"
    c = canvas.Canvas(str(path))
    for i, line in enumerate(rows):
        c.drawString(72, 750 - 22 * i, line)
    c.save()
    return report.build([path])["documents"][0]["validation"]


def test_negative_amount_fails(tmp_path):
    v = _build(tmp_path, ["NOTICE - Hostel Fee", "Ref: SVNIT/Hostel/9/2026-27", "Date: 10.11.2026",
                          "Tuition Fee: Rs. -8000", "Lab Fee: Rs. 1000", "Total: Rs. 9000", "Chief Warden"])
    assert "amount_non_negative" in v["failed_rules"] and v["status"] == "FAILED"


def test_deadline_before_issue_fails(tmp_path):
    v = _build(tmp_path, ["NOTICE - Semester Registration", "Ref: SVNIT/Acad/5/2026-27", "Date: 10.11.2026",
                          "Last date for semester registration is 01.11.2026.", "Registrar"])
    assert "R05" in v["failed_rules"] and v["status"] == "FAILED"
