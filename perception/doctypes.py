"""Which kind of document is this, and which named values does it carry?
academic_schedule | receipt | fee | internship | generic. None means unsupported.
Values are only taken from a line that names them; absent -> MISSING, never guessed."""
from __future__ import annotations
import re
from typing import Optional
from contracts.schemas import DocField
from contracts.helpers import missing, unreadable, present
from . import normalize as N
from .aliases import nfc
from .confidence import score
from .fields import ev, find_ref_tokens

_HEADING = re.compile(r"\b(?:notice|circular|announcement)\b|सूचना|परिपत्र|સૂચના|પરિપત્ર", re.I)
# wording that marks a notice even when the word "notice" is low on the page or absent
_NOTICE_BODY = re.compile(r"hereby\s*(?:informed|notified)|this is to inform|all\s+(?:the\s+)?(?:eligible\s+)?(?:students|candidates)", re.I)
_HEADING_LINE = re.compile(r"^.{0,30}(?:notice|circular|announcement)\s*$", re.I)
# the amount actually payable wins over an earlier "Total" that is before tax and charges
_PAYABLE = r"net\s*amount|amount\s*due|grand\s*total|net\s*payable|amount\s*payable"
_INTERNSHIP = re.compile(r"\b(?:internship|placement|recruitment|stipend)\b", re.I)
_FEE_WORD = re.compile(r"\b(?:fees?|fine|charges|deposit)\b|शुल्क|ફી", re.I)
_RECEIPT_CUES = [r"receipt", r"invoice", r"bill\s*no", r"cash", r"sub\s*-?\s*total", r"total", r"qty", r"tax|gst|pb1|ppn",
                 r"change|kembali", r"tunai"]

_NUMBER = r"(?:\d{1,3}(?:[.,]\d{2,3})+(?:[.,]\d{1,2})?|\d+(?:[.,]\d{1,2})?)(?!\d)"
_CURRENCY = r"(?:Rs\.?|INR|Rp\.?|₹|CHF|EUR|USD|€|\$)"
_AT_END = re.compile(rf"^(?P<label>.*?[^\W\d_].*?)(?:\s*[:\-]\s*|\s+|(?<=\d)(?=CHF|EUR|USD)){_CURRENCY}?\s*(?P<amt>{_NUMBER})\s*(?:/-)?\s*$", re.I)
_WITH_CURRENCY = re.compile(rf"(?P<label>[^\d:.,;]{{2,50}}?)\s*[:\-]?\s*{_CURRENCY}\s*(?P<amt>{_NUMBER})(?:\s*/-)?", re.I)

_SUMMARY = [("subtotal", r"sub\s*-?\s*total"), ("discount", r"disc(?:ount)?|diskon"),
            ("service_charge", r"service|svc"), ("tax", r"\b(?:tax|gst|cgst|sgst|vat|pb1|ppn|pajak)\b"),
            ("cash", r"\b(?:cash|tunai|paid)\b"), ("change", r"\b(?:change|kembali(?:an)?)\b"),
            ("total", r"\b(?:grand\s*total|total|amount\s*payable|jumlah)\b|कुल|કુલ")]
_NOT_AN_ITEM = re.compile(r"\b(?:no|date|time|table|phone|tel|ph|gstin|bill|receipt|invoice|order|qty|price|amount|item)\b", re.I)

_PLACE = re.compile(r"\b(?:room|hall|block|floor|semester|sem|ref)\b\s*(?:no\.?)?\s*$|/", re.I)


def parse_amount(text: str) -> Optional[str]:
    """'60.000' -> '60000', '1,23,456' -> '123456', '12.50' -> '12.50'. Two final digits are decimals."""
    t = N.to_ascii_digits(text.strip())
    if not re.fullmatch(_NUMBER, t):
        return None
    decimals = ""
    m = re.search(r"[.,](\d{1,2})$", t)
    if m:
        decimals, t = m.group(1), t[:m.start()]
    groups = re.split(r"[.,]", t)
    if len(groups) > 1 and len(groups[-1]) != 3:
        return None
    return "".join(groups) + (f".{decimals}" if decimals else "")


def _sums_to_total(lines: list) -> bool:
    """Strong evidence of a bill even when few keywords survive: the priced lines add up to the total."""
    items, totals = [], []
    for l in lines:
        m = _AT_END.match(l.strip())
        value = parse_amount(m["amt"]) if m else None
        if value is None or "." not in value:          # only money-like amounts such as 56.00
            continue
        (totals if re.search(r"total", m["label"], re.I) else items).append(float(value))
    return len(items) >= 3 and any(abs(sum(items) - t) < 0.01 for t in totals)


def looks_like_receipt(lines: list) -> bool:
    if _sums_to_total(lines):
        return True
    text = nfc("\n".join(lines).lower())
    cues = sum(1 for c in _RECEIPT_CUES + [_PAYABLE] if re.search(c, text))
    priced = sum(1 for l in lines if _AT_END.match(l.strip()))
    return cues >= 2 and priced >= 2 and bool(re.search(rf"total|jumlah|{_PAYABLE}", text))


def detect_type(lines: list, academic_notice: bool) -> Optional[str]:
    head = nfc(" ".join(lines[:6]))
    text = nfc(" ".join(lines))
    notice = bool(_HEADING.search(head) or _NOTICE_BODY.search(text)
                  or any(_HEADING_LINE.match(nfc(l.strip())) for l in lines[:14]))
    if not notice and looks_like_receipt(lines):
        return "receipt"
    if not (academic_notice or notice):
        return None
    if _INTERNSHIP.search(text):
        return "internship"
    if _FEE_WORD.search(head) and any(_WITH_CURRENCY.search(l) or (_FEE_WORD.search(l) and _AT_END.match(l)) for l in lines):
        return "fee"
    return "academic_schedule" if academic_notice else "generic"


# ------------------------------------------------------------------------------ values
def _slug(label: str) -> str:
    return re.sub(r"[^\w\u0900-\u097F\u0A80-\u0AFF]+", "_", nfc(label.lower())).strip("_") or "amount"


def _field(name: str, raw: str, value: Optional[str], page, line) -> DocField:
    e = ev(page.page_no, line.bbox, line.text)
    native = page.source == "native"
    if value is None:
        x = unreadable(raw, "could not read this value", 0.0, e)
    else:
        sc, why = score(native, line.conf, True, 0.9, 1.0, "read from a labelled line")
        x = present(raw, value, sc, why, e)
    return DocField(name=name, **x.model_dump())


def _absent(name: str) -> DocField:
    return DocField(name=name, **missing(f"no {name.replace('_', ' ')} found").model_dump())


def _receipt_fields(pages: list) -> list:
    out, items = [], 0
    for p in pages:
        for line in p.lines:
            m = _AT_END.match(line.text.strip())
            if not m:
                continue
            label, raw = m["label"].strip(), m["amt"]
            name = "payable" if re.search(_PAYABLE, label, re.I) else next((n for n, pat in _SUMMARY if re.search(pat, label, re.I)), None)
            if name:                                   # a repeated name (two tax lines) is kept twice
                out.append(_field(name, raw, parse_amount(raw), p, line))
            elif (not _NOT_AN_ITEM.search(label) or re.search(r"CHF|EUR|USD|₹", line.text)) and not N.find_dates(line.text):
                items += 1                             # the last number on an item line is its amount
                clean = re.sub(rf"(\s+(?:x\s*)?(?:{_NUMBER}|x))+$", "", label, flags=re.I)
                out.append(_field(f"item_{items}_name", clean, clean, p, line))
                out.append(_field(f"item_{items}_amount", raw, parse_amount(raw), p, line))
    if any(f.name == "payable" for f in out):
        names = {"total": "total_before_charges", "payable": "total"}
        out = [f.model_copy(update={"name": names.get(f.name, f.name)}) for f in out]
    if not any(f.name == "total" for f in out):
        out.append(_absent("total"))
    return out


def _fee_fields(pages: list, any_label: bool = False) -> list:
    out = []
    for p in pages:
        for line in p.lines:
            if find_ref_tokens(line.text) or (N.find_dates(line.text) and not re.search(_CURRENCY, line.text, re.I)):
                continue
            found = list(_WITH_CURRENCY.finditer(line.text))
            if not found:
                m = _AT_END.match(line.text.strip())
                named = m and (_FEE_WORD.search(m["label"]) or re.search(r"total|कुल|કુલ", m["label"], re.I)
                               or (any_label and not _NOT_AN_ITEM.search(m["label"]) and not _PLACE.search(m["label"])))
                found = [m] if named else []
            for m in found:
                label = m["label"].strip(" -")
                name = "total" if re.search(r"\btotal\b|कुल|કુલ", label, re.I) else _slug(label)
                out.append(_field(name, m["amt"], parse_amount(m["amt"]), p, line))
    return out


def _labelled(pages: list, name: str, pattern: str) -> DocField:
    for p in pages:
        for line in p.lines:
            m = re.search(rf"\b(?:{pattern})\b\s*[:\-]\s*(.+?)(?=\s{{2,}}|\s+(?:stipend|apply)\b|$)", line.text, re.I)
            if m:
                return _field(name, m.group(1), m.group(1).strip(" ."), p, line)
    return _absent(name)


def _internship_fields(pages: list) -> list:
    company = _labelled(pages, "company", "company|organi[sz]ation")
    stipend = _absent("stipend")
    for p in pages:
        for line in p.lines:
            m = re.search(rf"\bstipend\b\D{{0,15}}?(?P<amt>{_NUMBER})", line.text, re.I)
            if m and stipend.value is None:
                stipend = _field("stipend", m["amt"], parse_amount(m["amt"]), p, line)
    return [company, stipend]


def extract_fields(doc_type: str, pages: list) -> list:
    """Deadlines such as 'apply by' stay in events, where the other dates are."""
    if doc_type == "receipt":
        return _receipt_fields(pages)
    if doc_type == "internship":
        return _internship_fields(pages)
    if doc_type in ("fee", "generic"):            # on a fee notice every priced line is a charge
        return _fee_fields(pages, any_label=doc_type == "fee")
    return []
