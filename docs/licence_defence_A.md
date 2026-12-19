# Decision P4: PDF library and repository licence (A)

**Choice:** `pdfplumber` (text, words, tables) + `pypdfium2` (page rendering). **Not** PyMuPDF. Repository licence: **MIT** (B owns the final `LICENSE` file).

## Why (the defence)
1. **PyMuPDF is AGPL-3.0** (or a paid commercial licence). Importing it makes the whole project AGPL, including B's code and the Streamlit app. AGPL also reaches people who use the app over a network, so a hosted demo would oblige us to publish the source under AGPL. We would be accepting that for no gain we need.
2. **Everything we use is permissive.** Checked from the installed package metadata on 17 Dec 2026: pdfplumber MIT, pdfminer.six MIT, pypdfium2 Apache-2.0/BSD-3, pytesseract Apache-2.0, Tesseract Apache-2.0, opencv-python-headless Apache-2.0 (wheels bundle FFmpeg under LGPL), Pillow HPND, pydantic MIT, rapidfuzz MIT, reportlab BSD, numpy BSD. The Week 1 brief says "free tools only"; this keeps the licence question simple.
3. **Nothing important is lost.** pdfplumber gives word boxes and ruled tables, which is what the Document screen and the table reader need. pypdfium2 renders pages for OCR and for showing evidence boxes.
4. **Cost we accept:** pdfplumber is slower than PyMuPDF on big files and its borderless-table finder is weaker. Our limit is 15 pages and 10 MB, and we have a header-position fallback for borderless tables, so this does not matter here.

## If someone disagrees
Switching is cheap: only `perception/text_layer.py`, `perception/tables.py` (native part) and `perception/pipeline.py::_render_pdf_page` touch the library. But the repo would then have to be AGPL-3.0, which B must agree to in writing in the decision log.

## One thing not yet checked
Licences of any real notices or datasets we use as samples (SVNIT site terms, FUNSD, SROIE). Check those separately before committing any real file (plan section 9, Privacy).
