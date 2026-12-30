# Buddy checks

The person who did not build the module writes the expected result **before** running it.

| checker | date | module | input | expected | actual | fix |
|---|---|---|---|---|---|---|

To cover: required field blank or cut off; blurred, rotated or noisy scan; clear sample with a wrong total;
two documents that disagree; empty, corrupted or unsupported file.

## Known issues

- Clean generated fee and receipt PNGs were rejected with image preprocessing on and read with it off
  (seen on two images, 29 Dec; perception, open).

## Week 2 runs to do (A checks trust, B checks perception)

Write your expected result first, then run `streamlit run app/week2.py` and fill the table above.
Inputs: A20.pdf (blank total), a blurred copy of A05.png, A19.pdf (wrong total), A15.png + A16.png (venue
disagreement), an empty file.
