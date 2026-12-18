# Setup for the perception side (A)

Python 3.10+ (developed on 3.12).

## 1. Tesseract with English, Hindi and Gujarati
- **Windows:** install the UB-Mannheim build from https://github.com/UB-Mannheim/tesseract/wiki . In the installer tick **Hindi** and **Gujarati** under "Additional language data". Add the install folder to PATH (or set `TESSDATA_PREFIX` and `pytesseract.pytesseract.tesseract_cmd`).
- **macOS:** `brew install tesseract tesseract-lang`
- **Ubuntu/Debian:** `sudo apt install tesseract-ocr tesseract-ocr-hin tesseract-ocr-guj`

Check: `tesseract --list-langs` must list `eng`, `guj`, `hin`.

## 2. Python packages
```
python -m venv .venv
.venv\Scripts\activate          # Windows;  macOS/Linux: source .venv/bin/activate
pip install -r requirements/perception.txt
```

## 3. Fonts (only needed to generate Hindi/Gujarati sample documents)
Windows already has Nirmala UI. Linux: `sudo apt install fonts-noto-core`. macOS: install Noto Sans Devanagari and Noto Sans Gujarati.
Override with env vars `CAVEAT_FONT_DEVANAGARI`, `CAVEAT_FONT_GUJARATI`, `CAVEAT_FONT_LATIN` if the finder picks the wrong file.

## 4. Run
```
python -m perception.pipeline data/dev/a/A01.pdf             # JSON for one file
python -m perception.pipeline data/dev/a/A05.png --no-pre    # same, preprocessing OFF
python -m datagen.dev_set data/dev/a                          # regenerate the 12 dev documents + labels
python -m datagen.unseen 101 /tmp/unseen                      # a fresh unseen sample (seed 101)
python -m bench.quick_eval_a data/dev/a                       # accuracy: baseline / without / with preprocessing
python -m contracts.make_fixtures                             # rewrite the 6 contract fixtures
python -m pytest -q                                           # all tests (run from the repo root)
```
OCR results are cached in `.cache/caveat_ocr/` (add to `.gitignore`); delete it for a cold timing run.

## Buddy check (B runs this on A's code, from a fresh clone)
1. Steps 1-2 above, then `python -m pytest -q tests/perception tests/contracts` -> all green.
2. `python -m perception.pipeline data/dev/a/A07.png` -> four events, dates 24.11 and 26.11, merged cells flagged in `confidence_reason`.
3. Same file with `--no-pre` -> most fields missing/wrong (that is the point of the comparison).
4. Feed it: an empty file, a renamed `.exe`, a receipt photo -> each gives `supported: false` with a plain reason and no traceback.
5. Open `contracts/fixtures/*.json` and confirm B's tests load all six.
