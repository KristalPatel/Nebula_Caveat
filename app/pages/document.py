"""Document screen: upload a file, see each value beside its source.

    streamlit run app/pages/document.py"""
from __future__ import annotations

import re
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import cv2  # noqa: E402
import streamlit as st  # noqa: E402

from perception.pipeline import page_images, process  # noqa: E402
from trust.assess import assess  # noqa: E402

LOW = 0.85                                    # same as confidence_threshold in policy.yaml
EVENT_VALUES = ("course_code", "date", "start", "end", "venue")


def rows(result) -> list:
    """Every value of the document as (label, Extracted)."""
    out = [(n.replace("_", " "), getattr(result, n)) for n in ("title", "ref_no", "issue_date", "issuer")]
    out += [(f.name.replace("_", " "), f) for f in result.fields]
    for i, e in enumerate(result.events, 1):
        for n in EVENT_VALUES:
            x = getattr(e, n)
            if e.activity != "DEADLINE" or x.value is not None:       # a deadline has no room or course
                out.append((f"{e.activity} {i}: {n.replace('_', ' ')}", x))
    return out


def status(x) -> str:
    if x.value is None:
        return "❌ not read"
    return "✅ ok" if x.confidence >= LOW else "⚠️ check"


def plain(message: str) -> str:
    """'FIELD_MISSING: 1a2b:E1 audience is incomplete' -> 'Audience is incomplete'."""
    text = re.sub(r"^(?:[A-Z_]+:\s*)?(?:R\d\d:\s*)?(?:[0-9a-f]{8}:\w+\s+)?", "", message)
    return text[:1].upper() + text[1:]


def highlight(img, bbox):
    """A copy of the page with the box (fractions of the page) drawn on it, as RGB."""
    out = img.copy()
    h, w = out.shape[:2]
    x0, y0, x1, y1 = bbox
    cv2.rectangle(out, (int(x0 * w) - 6, int(y0 * h) - 6), (int(x1 * w) + 6, int(y1 * h) + 6), (0, 90, 255), 4)
    return cv2.cvtColor(out, cv2.COLOR_BGR2RGB)


@st.cache_data(show_spinner="Reading the document…")
def read(data: bytes, suffix: str):
    with tempfile.TemporaryDirectory() as d:
        path = Path(d) / f"upload{suffix}"
        path.write_bytes(data)
        result = process(path)
        return result, page_images(path) if result.supported else {}


def main() -> None:
    st.set_page_config(page_title="CAVEAT", layout="wide")
    st.title("CAVEAT: check a document")
    upload_tab, paste_tab = st.tabs(["Upload a file", "Paste text"])
    with upload_tab:
        up = st.file_uploader("Notice or receipt", type=["pdf", "png", "jpg", "jpeg", "webp", "docx", "txt"])
    with paste_tab:
        pasted = st.text_area("Paste the message or notice", height=200)
    if up is not None:
        data, suffix = up.getvalue(), Path(up.name).suffix.lower()
    elif pasted.strip():
        data, suffix = pasted.encode("utf-8"), ".txt"
    else:
        st.info("Upload a file or paste text to see what was read, how sure the system is, and what needs checking.")
        return
    result, images = read(data, suffix)
    if not result.supported:
        st.error(result.unsupported_reason)
        return
    verdict = assess(result)
    st.subheader(f"Type: {(result.doc_type or 'unknown').replace('_', ' ')} · Decision: {verdict.decision}")
    if verdict.reasons:
        st.warning("**Why**\n\n" + "\n".join(f"- {plain(r)}" for r in verdict.reasons))
    values = rows(result)
    left, right = st.columns(2)
    with left:
        st.dataframe([{"Field": n, "Value": x.value or "—", "Confidence": f"{x.confidence:.2f}" if x.value else "—",
                       "Status": status(x)} for n, x in values], hide_index=True, width="stretch")
        shown = [i for i, (_, x) in enumerate(values) if x.evidence]
        pick = st.selectbox("Show the source of", shown, format_func=lambda i: values[i][0]) if shown else None
    with right:
        if pick is not None:
            x = values[pick][1]
            st.caption(f"Page {x.evidence.page}: “{x.evidence.snippet}”")
            st.caption(x.confidence_reason)
            st.image(highlight(images[x.evidence.page], x.evidence.bbox), width="stretch")
    if result.warnings:
        with st.expander("Reading notes"):
            for warning in result.warnings:
                st.write(f"- {warning}")
    st.caption("Conflicts with other documents are not shown here: this screen reads one file and stores nothing.")


if __name__ == "__main__":
    main()
