# Week 1 accuracy (A's dev set, field level)

Same 12 labelled documents and the same comparison rules for both arms. Missing or wrong values count as errors.

| Arm | Header | Events | Claims | Overall |
|---|---|---|---|---|
| baseline b0 | 49/60 | 54/176 | 0/17 | **103/253 = 40.7%** |
| without preprocessing | 60/60 | 74/176 | 16/17 | **150/253 = 59.3%** |
| with preprocessing | 59/60 | 168/176 | 15/17 | **242/253 = 95.7%** |

## Per document (correct / expected)

| Document | Tags | B0 baseline | without | with |
|---|---|---|---|---|
| A01.pdf | clean, digital, en | 32/41 | 41/41 | 41/41 |
| A02.pdf | change_notice, digital, en | 4/11 | 11/11 | 11/11 |
| A03.pdf | clean, digital, separate_times, en | 15/23 | 23/23 | 23/23 |
| A04.pdf | deadline, digital, en | 4/6 | 6/6 | 6/6 |
| A05.png | scan, en | 4/29 | 5/29 | 29/29 |
| A06.jpg | photo, en | 4/23 | 5/23 | 23/23 |
| A07.png | low_contrast, merged_cells, en | 4/29 | 5/29 | 29/29 |
| A08.pdf | weekday_year_error, digital, en | 19/23 | 23/23 | 23/23 |
| A09.png | scan, devanagari_digits, hi | 4/23 | 5/23 | 20/23 |
| A10.png | change_notice, scan, hi | 4/11 | 10/11 | 8/11 |
| A11.png | scan, gujarati_digits, gu | 5/23 | 5/23 | 18/23 |
| A12.jpg | change_notice, photo, gu | 4/11 | 11/11 | 11/11 |

## Remaining errors with preprocessing (expected -> got)

- A09.png event MA201-BTECH2 end: `13:00` -> `08:00`
- A09.png event CS201-BTECH2 end: `13:00` -> `01:00`
- A09.png event EC203-BTECH2 end: `13:00` -> `01:00`
- A10.png header title title: `परीक्षा स्थगन संबंधी सूचना` -> `परीक्षा स्थगन संबंधी quel`
- A10.png claim claim1 old_value: `2026-11-25` -> `2028-28-24`
- A10.png claim claim1 event: `CS201` -> `None`
- A11.png event MA201-BTECH2 date: `2026-11-23` -> `None`
- A11.png event MA201-BTECH2 end: `13:00` -> `None`
- A11.png event CS201-BTECH2 date: `2026-11-25` -> `2020-11-05`
- A11.png event CS201-BTECH2 end: `13:00` -> `None`
- A11.png event EC203-BTECH2 end: `13:00` -> `02:00`