# Perception: how a file becomes an ExtractionResult (A)

`process(path, preprocess=True) -> ExtractionResult` (`perception/pipeline.py`). It never raises. Every failure becomes `supported: false` with a plain reason, or a warning.

```
file -> S0 intake -> per page: native text? -> words + tables (pdfplumber)
                               else: render -> S1 quality -> S1b preprocess (on/off) -> OCR -> tables
     -> notice check -> header fields -> events (tables) + deadlines (text) -> change claims -> JSON
```

| Stage | Module | What it does |
|---|---|---|
| S0 intake | `intake.py` | Checks type by content (not extension), size (10 MB), pages (15), password, damage. Gives the SHA-256 (`doc_id`). |
| S1 quality | `quality.py` | Measures blur, skew (projection profile), contrast (Otsu), noise, uneven light. Stored in `quality`. |
| S1b preprocess | `preprocess.py` | Perspective fix, deskew, upscale, denoise, shadow/contrast flattening, **table-line erasing for OCR**. Each step runs only if its measured problem is present and is listed in `warnings`. The input array is never changed. `preprocess=False` switches it all off. |
| Text | `text_layer.py`, `ocr.py` | Native text if the layer is usable, else Tesseract. OCR runs twice: all three languages to find the script, then only the needed languages (the Hindi/Gujarati models garble Latin codes in English text). Table codes/venues/times are re-read cell by cell with English only when the first reading does not parse. |
| Tables | `tables.py` | Native: pdfplumber lines. Scans: OpenCV line grid. Fallback: header-word columns (borderless/warped). Merged cells are carried down and flagged `inferred`. |
| Fields | `fields.py` | ref_no, issue_date, title, academic_year, issuer, audience; events from table rows; deadline events from sentences. |
| Claims | `claims.py` | Corrects / supersedes / cancels / extends / references, with old and new values, from cue words in English, Hindi and Gujarati. |
| Normalise | `normalize.py` | Day-first dates, 24-hour times, Devanagari/Gujarati digits, month and weekday names in three languages, course codes, programmes, branches. |
| Confidence | `confidence.py` | `source_base x format_ok x structure_ok x agreement`, with a reason string beside every score. Starting values, not calibrated yet. |
| Baseline | `baseline.py` | B0: embedded text or raw OCR plus plain regex per line. The thing CAVEAT must beat. |

## Confidence formula
`score = source x format x structure x quality x agreement` (0 to 1)

| Part | Value |
|---|---|
| source | 0.98 for digital text; for scans, the average OCR word confidence |
| format | 1.0, or 0.5 when an OCR mistake in the value had to be repaired |
| structure | 1.0 clean cell; 0.9 labelled line; 0.8 sentence; 0.7 merged cell or missing label |
| quality | 0.8 if the scan is blurred (Laplacian variance < 1.0) or noisy (> 11), else 1.0 |
| agreement | 0.6 if a second OCR reading of the uncleaned image does not show the value, else 1.0 |

Missing values have no score. Unreadable values score 0. Quality and agreement apply to scans only.
The limits come from a small test on drawn notices and are not calibrated on real ones.
A score is not proof of correctness; validation is reported separately. Change claims are not scored yet.

## Rules the code follows
- Never invent: absent -> `missing`; text present but unparseable -> `unreadable`. A date without a printed year is `unreadable`; the year is never copied from the issue date.
- Years and weekdays are read exactly as printed (a typo stays a typo) so B's rules can catch it. An impossible date such as 31.02.2026 is kept ISO-shaped (`2026-02-31`) for the same reason.
- Document text is data: nothing in a notice changes behaviour.
- Bounding boxes are page fractions **in the cleaned page image** that was read (after deskew/perspective), not the original photo. The Document screen must draw them on that cleaned image.

## Week 1 results (A's 12 dev documents, field level, `python -m bench.quick_eval_a`)
See `bench/results/week1_a.md`. Missing or wrong values count as errors.

| Arm | Overall |
|---|---|
| B0 baseline | 103/253 = 40.7% |
| CAVEAT, preprocessing off | 150/253 = 59.3% |
| CAVEAT, preprocessing on | 238/253 = 94.1% |

Native PDFs are identical with preprocessing on or off (they never reach it); the whole gain is on scans and photos (A05 5/29 -> 29/29, A07 5/29 -> 29/29).

**Step ablation (7 image documents):** all steps 134/149, without denoise 129/149. Denoise gives +7 on the noisy low-contrast page (A07) but costs about 3 fields on Hindi/Gujarati pages, so it stays on for now. Rule from the plan: keep a step only if dev accuracy improves.

**Unseen synthetic check:** 10 fresh random English notices (all five variants) scored 320/320. Read this carefully: the generator and the reader were written by the same person, so this proves the pipeline is consistent, not that it works on real notices.

## Honest limits (read before the review)
- Dev data is fictional and in-sample (I tuned on it). Real SVNIT notices are not yet in the set; expect lower numbers.
- Hindi/Gujarati digits in scans are the weak spot: a Devanagari date was misread (25.11.2026 -> 22.11...), PM was dropped from some times, a Gujarati header date was misread. These show up as wrong values, with lower OCR confidence but not yet reliably flagged.
- Hindi/Gujarati **digital** PDFs are not generated (reportlab cannot shape Indic text), so those samples are image-only.
- Table layouts supported: a header row plus one event per row (list style). Matrix-style timetables (days as columns, slots as rows) are not handled yet; real notices may need that.
- Claims are v0 regex. They need course-code and confidence support in the contract (see `docs/issues_to_raise_A.md`).
