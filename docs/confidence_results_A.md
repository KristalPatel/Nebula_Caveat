# Confidence test results

- Documents: 25; labelled values checked: 519
- Wrong values: 9; missing values: 4
- **Wrong values with confidence >= 0.85: 0**
- Of those, in an accepted document (not caught): 0
- Change claims have no confidence score and are not included.

## Scores of correct and wrong values

| Confidence | Correct | Wrong |
|---|---|---|
| 0.85 and above | 234 | 0 |
| 0.50 to below 0.85 | 191 | 1 |
| below 0.50 | 75 | 8 |

- Not yet verified by a person: DEV-A-21.json, DEV-A-22.json, DEV-A-23.json, DEV-A-24.json

| Document | Item | Field | Expected | Got | Confidence | Decision |
|---|---|---|---|---|---|---|
| A11.png | header | issue_date | 2026-11-04 | 2020-11-04 | 0.784 | REVIEW |
| A09.png | CS201-BTECH2 | end | 13:00 | 01:00 | 0.469 | REVIEW |
| A09.png | MA201-BTECH2 | start | 10:00 | 22:00 | 0.372 | REVIEW |
| A09.png | MA201-BTECH2 | end | 13:00 | 01:00 | 0.372 | REVIEW |
| A09.png | EC203-BTECH2 | end | 13:00 | 01:00 | 0.338 | REVIEW |
| A10.png | header | title | परीक्षा स्थगन संबंधी सूचना | परीक्षा स्थगन संबंधी quel | 0.336 | REVIEW |
| A11.png | CS201-BTECH2 | date | 2026-11-25 | 2020-11-05 | 0.318 | REVIEW |
| A09.png | header | title | सेमेस्टर परीक्षा समय-सारणी 2026-27 | asec परीक्षा समथ-सारणी 2026-27 | 0.28 | REVIEW |
| A11.png | CS201-BTECH2 | start | 10:00 | 21:00 | 0.21 | REVIEW |
| A11.png | MA201-BTECH2 | date | 2026-11-23 | - | - | REVIEW |
| A11.png | MA201-BTECH2 | end | 13:00 | - | - | REVIEW |
| A11.png | CS201-BTECH2 | end | 13:00 | - | - | REVIEW |
| A11.png | EC203-BTECH2 | end | 13:00 | - | - | REVIEW |
