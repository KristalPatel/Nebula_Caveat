# CAVEAT

Tells you what is true now across official notices, proves why, and says when it cannot know.

```
file -> perception (A) -> validation R01-R16 -> matching -> ledger -> assessment -> store
```

Reads PDF, PNG, JPG, DOCX, TXT and pasted text (contract 1.1).

Not built yet: certificates (C1-C7), a review queue screen, accept/reject of suggestions, and a single combined output.

## Setup (Python 3.11 or newer)

1. Install Tesseract with English, Hindi and Gujarati data (`tesseract --list-langs` must list `eng`, `hin`, `guj`).
   Ubuntu: `sudo apt install tesseract-ocr tesseract-ocr-hin tesseract-ocr-guj fonts-noto-core`. Windows and macOS: see `docs/setup_A.md`.
2. Create the environment and install:

```bash
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements/trust.txt -r requirements/perception.txt
python -m pytest -q              # the whole suite, from the repository root
```

## Use

```bash
python -m orchestrator.cli ingest notice.pdf scan.png        # read, check, decide, store (caveat.db)
python -m orchestrator.cli queue                              # notices waiting for a human
python -m orchestrator.cli show 3f9a                          # one notice: what was read, decision then and now
python -m orchestrator.cli check extraction.json              # run only the rules on an ExtractionResult JSON
```

Options: `--db PATH` (or env `CAVEAT_DB`), `--json`, `--policy policy.yaml`, `--no-preprocess` (ingest). Exit code 0 = done,
2 = a problem you can fix (the message says what). The same file twice changes nothing. Decisions are REJECT (not a notice,
unreadable), REVIEW (anything unresolved) or AUTO_ACCEPT; reason codes are in `docs/trust.md`.

## Week 2 report and screen

```bash
streamlit run app/week2.py   # several files at once: validation, confidence, conflicts, evidence, JSON
```

## Screen

```bash
streamlit run app/pages/document.py      # upload or paste; shows values, confidence and source text
```

It reads one file and stores nothing, so conflicts between documents appear only in the command-line tool.

## Rules and confidence

Rules R01-R14 are described in `docs/trust.md`, with R15 and R16 (totals). Rules never read confidence, so a wrong total
fails even when every value is read clearly. Confidence = source (0.98 for native text, else OCR word confidence)
x format x table structure x agreement between two readings; see `perception/confidence.py`. Values below 0.85 go to
review. A high score is not proof. Test results: `docs/confidence_results_A.md`.

## Measure

```bash
python -m bench.evaluate data/dev/a data/dev/b --require 24   # writes bench/results/p2_b.{json,md}
python -m bench.evaluate data/dev/a --arms with_preprocessing --cold
python -m bench.label_tool validate data/dev/b --expect 12
```

Arms: B0 baseline (regex + latest issue date wins), CAVEAT without preprocessing, CAVEAT with preprocessing. Missing and
wrong values both count as errors. `bench/quick_eval_a.py` is A's stand-in Week 1 evaluator. Labelling rules: `data/dev/b/LABELLING_GUIDE.md`.

## Layout

| Folder | Owner | Holds |
|---|---|---|
| `contracts/`, `perception/`, `datagen/`, `redteam/` | A | schema v1.1, extraction, fictional notice generator |
| `trust/`, `store/`, `orchestrator/`, `bench/`, `app/` | B | rules, matcher, ledger, assessment, SQLite store, CLI, evaluation |
| `tests/` | both | `perception`, `contracts` (A); `trust`, `e2e` (B) |

Licence: MIT.
