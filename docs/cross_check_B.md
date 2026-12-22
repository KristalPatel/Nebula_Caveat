# Cross-check log (B checks A)

Rule: nobody writes the test for their own module; a bug found here is fixed by the builder; a change needed in the
other person's folder goes in as an issue with the input, expected output and a failing test.

Everything in the first table was run by Claude in an automated sandbox on 19 Dec 2026 against commit `f8cf823`
(Tesseract eng+hin+guj, A's `docs/setup_A.md` buddy-check steps). **It is not a substitute for your own run on your
laptop from a fresh clone: repeat each step and add your rows below.**

| Date | Module | Input | Expected | Actual | Severity | Issue # |
|---|---|---|---|---|---|---|
| 19 Dec | tests | `pytest tests/perception tests/contracts` | all green | 52 passed | none | |
| 19 Dec | pipeline | `data/dev/a/A07.png` | 4 events, dates 24.11 and 26.11 | 4 events (EC401, ME403 on 2026-11-24; CE405, CH407 on 2026-11-26) | none | |
| 19 Dec | preprocessing | A07 with `--no-pre` | most fields missing or wrong | 0 events found (stronger than expected) | info | |
| 19 Dec | intake | empty `.pdf` | `supported: false`, plain reason | correct reason ("This file is empty.") but `doc_id` is `""` | low | worked around in `orchestrator/run.py` |
| 19 Dec | intake | PE file renamed `.png` | `supported: false` | correct ("a program file") | none | |
| 19 Dec | intake | truncated PDF | `supported: false` | "This PDF is damaged and cannot be opened." | none | |
| 19 Dec | intake | drawn receipt image | `supported: false` | rejected as not an academic notice | none | |
| 19 Dec | fixtures | all six in `contracts/fixtures/` | B's tests load them | `tests/trust/test_assess.py` loads all six | none | |
| 19 Dec | labels | `DEV-A-01.json` | A02's corrigendum listed in `relations` | `relations` is `[]` although its claim cites A01's reference | low | evaluator derives it from the cited reference |
| 19 Dec | perception | `A09.png`, `A11.png` (Hindi, Gujarati) | exam type and branches read | activity `OTHER`, `branches: []`, so B's matcher says AMBIGUOUS for events that the labels say are the same | medium | to raise with A |
| 19 Dec | perception | `A04.pdf`, `A12.jpg` (deadlines) | audience read | A04 has no year or semester; A12 has no audience at all; A12's claim has no course | medium | to raise with A |
| 19 Dec | labels | all `DEV-A-*.json` | `verified_by_human: true` | all `false` (the label note says a human must check them) | medium | A to verify |

## Your own checks (fill in on 22 Dec)

| Date | Module | Input | Expected | Actual | Severity | Issue # |
|---|---|---|---|---|---|---|
| | | | | | | |

## A checks B (A fills in on 22 Dec)

Use `contracts/fixtures/` as inputs to B's rules and matcher. For each rule R01-R14 write one input that should pass and one
that should fail.

| Date | Module | Input | Expected | Actual | Severity | Issue # |
|---|---|---|---|---|---|---|
| | | | | | | |
