# Buddy checks

The person who did not build the module writes the expected result **before** running it.

| checker | date | module | input | expected | actual | fix |
|---|---|---|---|---|---|---|

To cover: required field blank or cut off; blurred, rotated or noisy scan; clear sample with a wrong total;
two documents that disagree; empty, corrupted or unsupported file.

## Known issues

- Clean generated fee and receipt PNGs were rejected with image preprocessing on and read with it off
  (seen on two images, 29 Dec; perception, open).
