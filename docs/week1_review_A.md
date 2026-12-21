# Week 1 review: A's demo script (about 5 minutes)

1. **Unseen sample:** `python -m datagen.unseen <seed given by the mentor> /tmp/unseen`, then `python -m perception.pipeline /tmp/unseen/U<seed>.<ext>`. Show the JSON: fields, confidence + reason, evidence box.
2. **Preprocessing:** same file with `--no-pre`; show what breaks. Show `quality` (skew, contrast, noise) and the `preprocessing applied:` warning.
3. **Reproduce accuracy:** `python -m bench.quick_eval_a data/dev/a` (about 1 minute with the OCR cache, 2 minutes cold). Show the three-arm table in `bench/results/week1_a.md`.
4. **Bad inputs:** empty file, renamed `.exe`, receipt, password-protected PDF -> clear reasons, no crash (`tests/perception/test_robustness.py`).
5. **Blockers to discuss:** Hindi/Gujarati digit OCR; no real notices yet; contract gap for claims; matrix-style timetables.
