
# Decision record (updated 19 Dec 2026)

## 1. Product scope

Scope: SVNIT exam and academic notices and their changes.

- Notice languages: English, Hindi and Gujarati from the start, including headings, body text and tables.
- Inputs: Digital PDF, scanned PDF, PNG/JPG.
- Output: Per event date, start, end, venue, with state, history and evidence.
- Person A extracts what the paper says. Person B checks consistency and decides.
- Rules never use OCR confidence.
- A later date alone never replaces an earlier value.

## 2. PDF libraries and repository licence

- PDF libraries: `pdfplumber` for text, words and tables; `pypdfium2` for PDF rendering. PyMuPDF is not selected.
- Repository licence: MIT. Decision based on Person A's dependency licence review dated 17 December 2026 and Person B's acceptance dated 19 December 2026.
- Root `LICENSE` file: MIT. Person B is responsible for maintaining it.
- Third-party licences: Preserve applicable third-party and bundled-component notices. Verify dependency licence information before releases.
- Dataset and sample-document rights: Separate review pending for SVNIT notices, FUNSD and SROIE. Do not commit real samples until their usage terms are checked.

## 3. Trust and validation principles

- R01–R09 are the initial P1 validation rules.
- Validation rules must not use OCR confidence to determine correctness.
- Missing and unreadable values must remain distinguishable.
- Change claims must not automatically disable validation of unrelated events.
- Contract changes require agreement from both Person A and Person B, followed by a schema version bump, updated fixtures and passing tests from both teams.
