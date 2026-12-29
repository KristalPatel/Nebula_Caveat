"""Find fonts for Latin / Devanagari / Gujarati on Linux, Windows or macOS.
The Noto fonts shipped in datagen/assets/fonts are used first, so every machine renders the same.
Override with env vars CAVEAT_FONT_LATIN, CAVEAT_FONT_DEVANAGARI, CAVEAT_FONT_GUJARATI (and *_BOLD)."""
import os
from pathlib import Path

BUNDLED = Path(__file__).parent / "assets" / "fonts"

_CANDS = {
    "Latin": ["/usr/share/fonts/truetype/noto/NotoSans-{w}.ttf", "/usr/share/fonts/truetype/liberation/LiberationSans-{w}.ttf",
              "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "C:/Windows/Fonts/arial{b}.ttf",
              "/System/Library/Fonts/Supplemental/Arial{B}.ttf", "/Library/Fonts/Arial{B}.ttf"],
    "Devanagari": ["/usr/share/fonts/truetype/noto/NotoSansDevanagari-{w}.ttf", "C:/Windows/Fonts/Nirmala{S}.ttf",
                   "C:/Windows/Fonts/mangal.ttf", "/System/Library/Fonts/Supplemental/NotoSansDevanagari-{w}.ttf",
                   "/System/Library/Fonts/Kohinoor.ttc", "/System/Library/Fonts/Supplemental/DevanagariMT.ttc"],
    "Gujarati": ["/usr/share/fonts/truetype/noto/NotoSansGujarati-{w}.ttf", "C:/Windows/Fonts/Nirmala{S}.ttf",
                 "C:/Windows/Fonts/shruti.ttf", "/System/Library/Fonts/Supplemental/NotoSansGujarati-{w}.ttf",
                 "/System/Library/Fonts/Supplemental/Gujarati Sangam MN.ttc"],
}
_KEYWORDS = {"Latin": ["notosans-regular", "liberationsans-regular", "dejavusans", "arial"],
             "Devanagari": ["devanagari", "nirmala", "mangal"], "Gujarati": ["gujarati", "nirmala", "shruti"]}


def find_font(script: str, bold: bool = False) -> str:
    env = os.environ.get(f"CAVEAT_FONT_{script.upper()}" + ("_BOLD" if bold else ""))
    if env and Path(env).exists():
        return env
    w, b, B, S = ("Bold", "bd", "Bold", "b") if bold else ("Regular", "", "", "")
    own = BUNDLED / f"NotoSans{'' if script == 'Latin' else script}-{w}.ttf"
    if own.exists():
        return str(own)
    for c in _CANDS[script]:
        p = c.format(w=w, b=b, B=B, S=S)
        if Path(p).exists():
            return p
    roots = ["/usr/share/fonts", "/Library/Fonts", "/System/Library/Fonts", "C:/Windows/Fonts",
             str(Path.home() / ".fonts"), str(Path.home() / "Library/Fonts")]
    for root in roots:
        for f in Path(root).rglob("*") if Path(root).exists() else []:
            n = f.name.lower()
            if f.suffix.lower() in (".ttf", ".otf") and any(k in n for k in _KEYWORDS[script]) \
                    and (("bold" in n) == bold):
                return str(f)
    raise FileNotFoundError(f"No {script} font found. Install Noto Sans {script} or set CAVEAT_FONT_{script.upper()}.")
