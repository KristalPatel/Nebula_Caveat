# Items for B before the contract freeze (19 Dec)

1. **ChangeClaim has no course.** A corrigendum says "the venue of CS201 changed", but `ChangeClaim` only has `event_id`, which refers to an event in the *same* document (a corrigendum usually has none). For now claims carry `event_id = "course:CS201"`. Proposal: add `course_code: Optional[str]` to `ChangeClaim`, and optionally `confidence` and `confidence_reason`. Needs both of us to agree, then a version bump.
2. **Claims have no confidence**, so a misread old date (`2028-22-24`) cannot be marked low-confidence. Same proposal.
3. **Impossible dates** stay ISO-shaped (`2026-02-31`) so R02 can fail. A date with no printed year is `unreadable` with `value=None`.
4. **Programme `MTECH`** is accepted in addition to BTECH/MSC/MBA/PHD (the plan lists four).
5. **Label format** follows plan section 9, plus optional keys per case: `header`, `audience`, `claims`, `per_doc`, `verified_by_human`. Event key convention: `<COURSE_CODE>-<PROGRAMME><YEAR>`, deadlines `DEADLINE-<date>`. B's `evaluate.py` should ignore keys it does not know.
6. **Evidence boxes** are fractions of the cleaned page image (after deskew/perspective). The Document screen needs the cleaned image to draw them correctly; ask A for `render_for_display(path, page)`.
7. **Suggested rule:** end time must be after start time (catches a lost "PM").
8. `event_id` format is `<first 8 hex of doc_id>:E<n>`; claim ids `<8 hex>:C<n>`.
