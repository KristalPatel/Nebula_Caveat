# Trust layer (B)

Input: an `ExtractionResult` from perception (A). Output: an `Assessment`. Rules never read OCR confidence; only the
decision policy does.

## Rules

| ID | Rule | Severity | Scope | Phase |
|---|---|---|---|---|
| R01 | Output matches schema | critical | document | P1 |
| R02 | Date exists | critical | event | P1 |
| R03 | Weekday matches date | critical | event | P1 |
| R04 | Year consistent with issue date and academic year | critical | event | P1 |
| R05 | Event not before issue date | warning | event | P1 |
| R06 | Duration 15 min to 4 h | critical | event | P1 |
| R07 | Course code pattern | warning | event | P1 |
| R08 | Reference number well formed | warning | document | P1 |
| R09 | Venue present | warning | event | P1 |
| R10 | No audience clash (same audience, overlapping time, different courses) | critical | event, within the notice | P2 |
| R11 | No venue clash (same room and time, different courses) | warning | event, within the notice | P2 |
| R12 | Change claim has a target and (where needed) a new value | critical | claim | P2 |
| R13 | New value differs from old value | warning | claim | P2 |
| R14 | Same reference number, different content, against held notices | critical | document | P2 |

Each rule returns `pass`, `fail` or `not_run`. Unknown audience or time is `not_run`, never a clash. Disjoint audiences
are a verified pass for R10. R11 cannot honour "unless a shared sitting is stated": the contract has no such field, so any
same-room same-time pair of different courses fails (a warning).

## Matcher (`trust/matcher.py`)

Key: course code, exam type, programme, year/semester, branches, academic year. Date, time, venue and titles are never in the key.

| Verdict | When |
|---|---|
| DIFFERENT | any known part contradicts (including disjoint branches) |
| AMBIGUOUS | nothing contradicts but a part is missing on either side, or branches overlap only partly |
| MATCH | every part is known on both sides and compatible (`ALL` is compatible with any branch) |

Claims anchor to events with `match_claim`. An exact event_id match can anchor directly; otherwise, a held reference
number and matching course code are required. Claims without a reference cannot be anchored through reference/course
matching. The course comes from `event_id = "course:CODE"` (contract gap documented by A).
## Ledger (`trust/ledger.py`)

`resolve(claims, edges)` is recomputed from the full set every time. A change claim has **no effect without an accepted
edge**; without one it only contests the value it disagrees with. "Latest issue date wins" is never used (it exists only in
`trust/baseline.py`, for comparison).

| State | Meaning |
|---|---|
| CONFIRMED | exactly one live value (duplicates collapse) |
| CONTESTED | two or more live values, a supersession cycle, or events grouped together that do not all match each other |
| CANCELLED | the only live statement is a cancellation |
| UNKNOWN | no value at all |

Source claims and human decisions stay apart: an edge carries `source` = `certificate` or `human`. Claims that cannot be
attached are listed, not guessed: `ambiguous_claims`, `orphan_claims` (target notice not held), `unusable_claims`,
`dangling_edges`. A claim may also correct an earlier claim (A corrected by B, B by C).

Certificates (C1-C7), human review and the review UI are P3.

## Decision (`trust/assess.py`)

Reasons are `"CODE: explanation"`.

| Decision | Codes |
|---|---|
| REJECT | SCHEMA_INVALID, UNSUPPORTED_DOCUMENT, NO_CONTENT |
| REVIEW | TYPE_NEEDS_REVIEW, CRITICAL_RULE_FAILED, FIELD_MISSING, FIELD_UNREADABLE, LOW_CONFIDENCE, AMBIGUOUS_EVENT_MATCH, IDENTITY_CONFLICT, AMBIGUOUS_CLAIM_TARGET, ORPHAN_CLAIM, UNRESOLVED_CLAIM, CONTESTED, ISSUER_MISSING, ISSUER_UNKNOWN |
| AUTO_ACCEPT | ALL_CHECKS_PASSED (nothing above) |
| note only | WARNING_RULE_FAILED never changes the decision |

Critical fields: course code, audience (programme, year or semester, branches), date, start, end, venue. A deadline needs
only audience and date. Confidence below `policy.yaml: confidence_threshold` (0.85 until frozen) goes to review, as does a
present field with no confidence. Until certificates exist, a notice that changes another one is CONTESTED and goes to review.

Fee, receipt, internship, event and generic documents are always reviewed; only academic schedules can be auto-accepted.

Total checks (critical, one currency unit of rounding allowed): R15 on a fee notice, charges other than fines add to the
total; on a receipt, subtotal (or items) + tax + service - discount = total. R16, receipt items add to the subtotal.

Decisions are a snapshot taken at upload. The ledger is live, so `show` also prints the decision *now*.
