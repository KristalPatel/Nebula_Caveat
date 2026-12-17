# Trust layer

| ID | Rule | Severity | Phase |
|---|---|---|---|
| R01 | Output matches schema | critical | P1 |
| R02 | Date exists | critical | P1 |
| R03 | Weekday matches date | critical | P1 |
| R04 | Year consistent with issue date and academic year | critical | P1 |
| R05 | Event not before issue date | warning | P1 |
| R06 | Duration 15 min to 4 h | critical | P1 |
| R07 | Course code pattern | warning | P1 |
| R08 | Reference number well formed | warning | P1 |
| R09 | Venue present | warning | P1 |
| R10 | No audience clash | critical | P2 |
| R11 | No venue clash | warning | P2 |
| R12 | Change claim has target and new value | critical | P2 |
| R13 | New value differs from old | warning | P2 |
| R14 | Same reference, different content | critical | P2 |

R01 has no not_run case: it always runs.
