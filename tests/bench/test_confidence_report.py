from bench.confidence_report import compare_document, render
from contracts.helpers import missing, present
from contracts.schemas import DocField, ExtractionResult


def test_a_confident_wrong_value_and_a_missing_one_are_both_listed():
    total = DocField(name="total", **present("9500", "9500", 0.97, "test").model_dump())
    result = ExtractionResult(doc_id="a" * 64, source_name="x.png", supported=True, fields=[total], engine="test", seconds=0.0,
                              **{k: missing("test") for k in ("ref_no", "issue_date", "issuer", "title", "academic_year")})
    label = {"per_doc": {"x.png": {"header": {}, "values": {"total": "9800", "tax": "10"}}}}
    checked, rows = compare_document(result, label, "x.png")
    assert checked == 2
    assert rows == [("value", "total", "9800", "9500", 0.97), ("value", "tax", "10", None, None)]
    text = render({"documents": 1, "checked": 2, "unverified": [], "failed": [], "uncaught": [],
                   "high": rows[:1], "rows": [("x.png", *r, "REVIEW") for r in rows]}, 0.85)
    assert "confidence >= 0.85: 1" in text and "missing values: 1" in text
