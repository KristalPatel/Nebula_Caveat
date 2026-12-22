# Perception (Person A) - Week 1 notes

## What exists
| Week 1 task | Where |
|---|---|
| Contract + 6 fixtures | `contracts/schemas.py`, `contracts/fixtures/*.json` (regenerate: `python -m contracts.make_fixtures`) |
| Intake, hashing, rejects | `perception/intake.py` |
| Quality measures | `perception/quality.py`, `perception/text_layer.py` |
| Preprocessing (switchable) | `perception/preprocess.py` (`flatten, deskew, remove_lines, denoise, clahe, upscale`) |
| OCR (Tesseract eng+hin+guj) | `perception/ocr.py` |
| Header, table, claims extraction | `perception/fields.py`, `perception/claims.py`, `perception/normalize.py` |
| Single entry point | `perception/pipeline.py`: `process(path, preprocess=True)` never raises |
| Synthetic data + noise | `datagen/make_notice.py`, `datagen/build_dev_set.py`, `redteam/degrade.py` |
| A-side accuracy check | `bench/quick_eval.py` (B owns the official `bench/evaluate.py`) |
| Tests | `tests/` (33) |

## Setup (Windows)
1. Install Python 3.11+ and Git.
2. Install Tesseract (UB Mannheim build). In the installer tick **Additional language data: Hindi and Gujarati**.
   Then run `tesseract --list-langs` and check you see `eng`, `guj`, `hin`.
   If the command is not found, either add `C:\Program Files\Tesseract-OCR` to PATH or set `TESSERACT_CMD`.
3. `python -m venv .venv` then `.venv\Scripts\activate`
4. `pip install -r requirements/perception.txt`
5. `python -m pytest -q` (the Tesseract tests skip themselves if it is missing).
6. `python -m datagen.build_dev_set data/dev/a` (rebuild samples) and `python -m bench.quick_eval data/dev/a`.
7. One file: `python -m perception data\dev\a\dev_a_04_scan_en.pdf` (add `--no-preprocess` for the baseline).

## Design decisions (defence ready)
* **PDF libraries: pdfplumber (MIT) for text + word boxes, pypdfium2 (Apache/BSD) to render pages.**
  PyMuPDF is AGPL-3.0: using it would force the whole repo (including B's code) to AGPL, or a paid
  licence. The brief says "free and open-source tools only", and pdfplumber + pypdfium2 give the same
  two things we need (words with boxes, page images) with no licence conflict and pure `pip` wheels on Windows.
  The repo can use MIT. (Tell B so the repo LICENSE matches.)
* **One extraction path.** Native text and OCR both become `Page -> Line -> Word` with boxes in page fractions,
  so tables, evidence boxes and confidence work the same for PDF text, scans and photos.
* **Rule-based extraction**, no LLM: header labels, a table-header detector that learns the column positions, and
  a pattern fallback when OCR loses the header row (rows then get structure x0.8, so they go to review).
* **Never invent.** Missing cell -> `missing`; unparseable -> `unreadable`; a year that is not printed is not
  copied from the issue date; a non-existent date (31-02) is kept as printed with `format check failed` so B's rule R02 can fail it.
* **Confidence** = mean word confidence x structure factor x format factor. Native text starts at 0.98. This is
  an uncalibrated score; calibration is a Week 3 job.
* **Event id** = `COURSECODE-PROGRAMME+YEAR` (e.g. `CS203-BTECH2`); rows whose code cannot be read get `ROWn-...`.

## Preprocessing experiment (keep a step only if dev accuracy improves)
12 fictional dev samples, 261 labelled fields, same files and comparison rules for both runs:

| Steps | Field accuracy |
|---|---|
| none (baseline) | 75.9% |
| deskew, remove_lines, upscale | 85.1% |
| + flatten | 93.1% |
| + flatten + clahe | 88.5% (**worse, dropped**) |
| + flatten + denoise | 93.5% (+0.4 pt, about one field, **not kept**) |

Default (`DEFAULT_STEPS`) = `flatten, deskew, remove_lines, upscale` -> **94.3%** vs 75.9% without preprocessing.
Native-text PDFs are identical in both runs: preprocessing only matters for scans and photos
(scan 3/28 -> 28/28, phone photo 0/28 -> 15/28).

## Honest limits (put these in "What Failed")
* All samples are synthetic and made by our own generator, so 94% is **not** a real-world number. The extractor
  assumes left-aligned columns under their header; real SVNIT notices may be centred, split across pages or use merged cells.
  Add the ~10 real notices, re-run, and expect the number to fall.
* The hard phone photo (blur + shadow + 4 deg tilt + heavy JPEG) still reads only 15/28; digits like `13` -> `43` and `CS` -> `S`/`6`
  are read wrongly. Those rows get low confidence or become `unreadable`, so they route to review.
* Hindi/Gujarati OCR uses Latin course codes and numerals in our samples. Real mixed-language notices will differ.
* Hindi/Gujarati cue phrases for corrections (`के स्थान पर`, `ને બદલે`) are only the ones our generator uses.
* Native Indic PDFs from some generators contain `(cid:N)` placeholders; they are stripped, and a page that is mostly
  unmapped glyphs falls back to OCR.

## Label check (must be done by a human)
The generator writes the labels, so they are correct by construction, but a rendering bug could still make a file
differ from its label. For each file in `data/dev/a`, open it next to its `.label.json` and tick: ref no, issue date,
every course code/date/time/venue. Record who checked and when in `data/dev/a/CHECKED.md`.

## Buddy check for B
1. `pip install -r requirements/perception.txt` then `python -m pytest -q` passes.
2. `python -m perception data\dev\a\dev_a_01_clean_en_timetable.pdf` prints valid JSON.
3. Load every `contracts/fixtures/*.json` with `ExtractionResult.model_validate`.
4. Try a file that is not a notice (a photo, a renamed .exe, an empty PDF): you get `supported: false` and a plain reason.

## Real SVNIT notices (21 Dec): what they taught us
Four real notices were run through the pipeline. Originals stay in `data/raw/` (never committed: they carry staff names and signatures).
Labels were written by reading the notices by eye and are committed in `data/dev/a_real/`. Run them with
`python -m bench.quick_eval data/dev/a_real --files data/raw`.

| Notice | What it is | Result |
|---|---|---|
| CSE End Sem timetable (3-page scan) | Matrix table: dates down the side, one column per programme and semester, several courses per cell | 156/171 fields (91.2%) with cleaning, 104/171 without |
| Internship notice (Mech. Engg., native PDF) | Academic deadline and presentation date inside sentences | 13/13 |
| Mess change notice (hostel scan) | Hostel/mess circular, out of the frozen scope | correctly "unsupported" |
| Mess vacation notice (hostel scan) | Same | correctly "unsupported" |

Combined 171/186 = 91.9% (64.0% without preprocessing). **Not a fair number:** the extractor was tuned on these same files.
It needs unseen real notices before any real-world claim.

What failed on the real timetable (go into `what_failed_A.md`):
* `ref_no`: the number in the middle is handwritten ("1530"); OCR cannot read it, so the field is `unreadable` (correct behaviour, counted as an error).
* CS301 (B.Tech III, 27 Nov): the cell is lost by the scan. No event is produced; the cell is listed in `warnings`.
* CS231 (B.Tech II, 2 Dec): text overflows the cell border and the code is lost; an event with an `unreadable` code is emitted so it goes to review.
* Codes such as `(C8331)` are OCR look-alike errors for `CS331`. They are repaired, with confidence x0.6 and the reason shown.
* OCR reads "III" as "Il": the year is taken from the semester (5th sem = year 3) with a warning.
* Venue is not in this table (it is on a separate seating page), so every event has venue `missing`.
* Date ranges ("4 Jan - 30 Apr 2027") are skipped: the contract holds one date per event.
