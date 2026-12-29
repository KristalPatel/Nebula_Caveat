import pytest

from perception import doctypes as D


@pytest.mark.parametrize("raw,value", [("60.000", "60000"), ("60,000", "60000"), ("1,23,456", "123456"),
                                       ("12.50", "12.50"), ("1,234.50", "1234.50"), ("8000", "8000"), ("12,3456", None)])
def test_amounts(raw, value):
    assert D.parse_amount(raw) == value


@pytest.mark.parametrize("lines,academic,expected", [
    (["NOTICE", "Internship opportunity", "Company: Acme Labs"], False, "internship"),
    (["NOTICE", "Hostel Mess Fee Circular", "Mess fee: Rs 18000. Fine: Rs 500."], True, "fee"),
    (["NOTICE", "Library will stay closed on Sunday"], False, "generic"),
    (["WARUNG SEDAP", "Nasi Goreng 1 25.000", "Es Teh 2 10.000", "TOTAL 35.000", "Tunai 50.000"], False, "receipt"),
    (["CULTURAL NIGHT", "Come with your friends"], False, None),
])
def test_type(lines, academic, expected):
    assert D.detect_type(lines, academic) == expected


def test_item_line_with_quantity_keeps_the_last_number_as_amount():
    m = D._AT_END.match("Es Teh 2 10.000")
    assert (m["label"], m["amt"]) == ("Es Teh 2", "10.000")


def test_stipend_amount_is_not_cut_short():
    assert D._WITH_CURRENCY.search("Stipend: Rs 20000 per month")["amt"] == "20000"


def test_fee_notice_keeps_charges_without_the_word_fee_and_skips_the_reference():
    from perception.common import Line, PageData, Word
    texts = ["Ref: SVNIT/Hostel/Fee/18/2026-27", "Room rent 12000", "Total 12000"]
    lines = [Line([Word(t, (0.1, 0.1 + 0.05 * i, 0.9, 0.13 + 0.05 * i))]) for i, t in enumerate(texts)]
    fields = D.extract_fields("fee", [PageData(1, "native", [], lines)])
    assert [(f.name, f.value) for f in fields] == [("room_rent", "12000"), ("total", "12000")]
