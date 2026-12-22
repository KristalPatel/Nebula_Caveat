# CAVEAT

Tells you what is true now across official notices, proves why, and says when it cannot know.

```
file -> perception (A) -> validation R01-R14 -> matching -> ledger -> assessment -> store
```

Status: P2 (first pipeline). Certificates (C1-C7), human review and the Streamlit app are P3.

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
| `contracts/`, `perception/`, `datagen/`, `redteam/` | A | schema v1.0 (frozen), extraction, fictional notice generator |
| `trust/`, `store/`, `orchestrator/`, `bench/`, `app/` | B | rules, matcher, ledger, assessment, SQLite store, CLI, evaluation |
| `tests/` | both | `perception`, `contracts` (A); `trust`, `e2e` (B) |

Licence: MIT.
