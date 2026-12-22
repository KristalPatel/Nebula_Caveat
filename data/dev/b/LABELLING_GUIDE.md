# Labelling the B development set (12 documents)

No B documents or labels are in the repository yet. They must come from you: fictional or fully redacted notices only
(no real identity documents, no personal data; check the licence of anything you reuse).

## Rules

1. Write the label **before** running CAVEAT on the document. Never copy values from the system's output.
2. Read each value by eye from the printed or displayed source.
3. Run `python -m bench.label_tool template DEV-B-01 B01.pdf B02.pdf` for a blank label, then replace every `TODO`.
4. A second person checks it; record them in `provenance.second_checker` and then set `verified_by_human` to `true`.
5. Validate: `python -m bench.label_tool validate data/dev/b --expect 12`.

## Value conventions

- Dates `YYYY-MM-DD`, times `HH:MM` (24 h), course codes and venues as printed (`CS201`, `LH-101`).
- `null` = do not score this value. `"<absent>"` = the notice does not state it, so the system must not invent it.
- Not a notice (receipt, poster, blank page): in `per_doc[file]` add `"supported": false` and leave its `fields` empty.
- A change notice: put its claims in `per_doc[file].claims` (kind, target_ref, field, old_value, new_value, event = course
  code) and list the relation in `relations` (`{"new": "B02.pdf", "old": "B01.pdf", "kind": "CORRECTS"}`).
- Documents may refer to files in `data/dev/a` (as A's labels do). If you omit a relation, the evaluator derives it only when
  a claim cites the reference number of a labelled notice.

## Suggested coverage (A's set already has clean, scanned, photo, merged-cell, Hindi and Gujarati notices)

| Case | Documents | Why |
|---|---|---|
| 01 | clean timetable + its corrigendum citing its reference (venue) | D1, claim anchoring |
| 02 | timetable + later notice with a new date, no reference | later date must not win |
| 03 | two timetables, same course title, different branches and codes | branch trap |
| 04 | timetable + postponement scan (SUPERSEDES) | claim from a scan |
| 05 | timetable + cancellation (CANCELS) | CANCELLED path |
| 06 | rotated or dim phone photo of a timetable | preprocessing |
| 07 | timetable with an audience or venue clash | R10, R11 |
| 08 | corrigendum citing a notice you do not hold | orphan claim |
| 09 | receipt or poster | unsupported |

Adjust freely; the exit gate is **12 labelled documents** in `data/dev/b/` plus A's 12.
