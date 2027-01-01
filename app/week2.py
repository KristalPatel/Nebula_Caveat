"""Week 2 demo:  streamlit run app/week2.py"""
import json
import sys
import tempfile
from pathlib import Path

import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from trust import report  # noqa: E402

st.set_page_config(page_title="CAVEAT: Week 2", layout="wide")
st.title("CAVEAT: intelligence and verification")
files = st.file_uploader("Upload one or more documents", type=["pdf", "png", "jpg", "jpeg", "webp", "docx", "txt"],
                         accept_multiple_files=True)
pasted = st.text_area("Or paste notice text")

if st.button("Check", type="primary"):
    with tempfile.TemporaryDirectory() as tmp, st.spinner("Reading and checking..."):
        paths = []
        for i, f in enumerate(files or []):
            folder = Path(tmp, str(i))
            folder.mkdir()
            p = folder / Path(f.name).name
            p.write_bytes(f.getvalue())
            paths.append(p)
        if pasted.strip():
            p = Path(tmp, "pasted.txt")
            p.write_text(pasted, encoding="utf-8")
            paths.append(p)
        st.session_state["out"] = report.build(paths) if paths else None
    if not paths:
        st.warning("Add a file or paste some text first.")

out = st.session_state.get("out")
if out:
    st.subheader(f"Conflicts between documents: {len(out['conflicts'])}")
    for c in out["conflicts"]:
        st.error(c["explanation"])
        st.table([{"source": v["source_name"], "value": v["value"],
                   "evidence": (v["evidence"] or {}).get("snippet", "")} for v in c["values"]])
    for d in out["documents"]:
        st.header(d["source_name"])
        if d["error"]:
            st.error(d["error"])
            continue
        status = d["validation"]["status"]
        a, b, c = st.columns(3)
        a.metric("Validation", status)
        b.metric("Decision", d["decision"])
        c.metric("Conflicts", len(d["conflicts"]))
        for m in d["validation"]["messages"]:
            st.error(m)
        ocr = [x for x in d["conflicts"] if x["kind"] == "cross_attempt"]
        for x in d["conflicts"]:
            if x["kind"] != "cross_attempt":
                st.warning(x["explanation"])
        if ocr:
            with st.expander(f"{len(ocr)} OCR reading disagreements"):
                for x in ocr:
                    st.write(x["explanation"])
        st.dataframe([{"field": k, "value": v or "missing",
                       "confidence": d["confidence"][k],
                       "flag": "ok" if v and (d["confidence"][k] or 0) >= 0.85 else "check",
                       "why": d["confidence_reason"][k],
                       "evidence": d["evidence"].get(k, {}).get("source_text", "")}
                      for k, v in d["fields"].items()], hide_index=True)
        with st.expander("Why this decision"):
            st.write(d["reasons"] + d["warnings"])
        with st.expander("JSON"):
            st.json(d)
    st.download_button("Download JSON", json.dumps(out, indent=2, ensure_ascii=False), "caveat_report.json")
