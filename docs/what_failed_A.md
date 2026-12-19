# What Failed (A): real entries, newest findings first

| # | Case | Input | Expected | Got | Stage | Root cause | Fixed? | Next |
|---|---|---|---|---|---|---|---|---|
| 1 | A10 old date | Hindi scan, "25.11.2026" in Devanagari digits | `2026-11-25` | `2028-22-24` | OCR (hin) | Tesseract Hindi misreads Devanagari digits | **No** | Re-read digit runs; flag impossible dates with low confidence; compare Tesseract vs PaddleOCR on digits |
| 2 | A09 end time | Hindi scan, "01:00 PM" | `13:00` | `01:00` | OCR + normalise | "PM" lost, so 01:00 is read as 1 a.m. | **No** | Mark end < start as suspicious in the confidence/agreement factor; ask B for an end-after-start rule |
| 3 | A11 issue date | Gujarati scan, header date in Gujarati digits | `2026-11-04` | `2020-11-04` | OCR (guj) | Gujarati digit recognition is weak | **No** | Same as #1 |
| 4 | A09/A10 title | Hindi scan, "NOTICE" heading garbled | exact title | `asec ... समथ-...` | OCR | Heading font/shaping misread | Partly (fallback finds the right line, text still noisy) | Lower confidence when the title is noisy |
| 5 | A06 code | English photo, MS114 | `MS114` | `[15114` | OCR | Multi-language model garbled Latin letters | **Yes** | Cell re-read with English only and a restricted alphabet |
| 6 | A05 rows | English scan with table | 4 rows | no rows | OCR | Ruling lines made Tesseract skip table text | **Yes** | Erase table lines before OCR (grid still found on the original) |
| 7 | A05 codes | English scan | `CS301` | `(5301` | OCR | `eng+hin+guj` confuses Latin | **Yes** | Two-pass OCR: find the script, then re-read with only needed languages |
| 8 | A02 claims | Corrigendum PDF | 1 claim | 2 claims, one empty | Claims | Fuzzy header matching treated the word "dated" as a "Date" column, making a fake table | **Yes** | Strict header matching in the borderless fallback; heading-only "Corrigendum" no longer a claim |
| 9 | A04 issuer | Short PDF | `Registrar` | missing | Fields | Issuer search only looked below 50% of the page | **Yes** | Search from 20% down |
| 10 | Quality | Every page | contrast measured correctly | flagged low contrast on every page | Quality | Percentile contrast is wrong for sparse pages | **Yes** | Otsu foreground/background contrast |
