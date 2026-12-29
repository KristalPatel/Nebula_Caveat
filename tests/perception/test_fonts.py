from pathlib import Path

import pytest
from PIL import ImageFont

from datagen.fonts import BUNDLED, find_font


@pytest.mark.parametrize("script", ["Latin", "Devanagari", "Gujarati"])
@pytest.mark.parametrize("bold", [False, True])
def test_bundled_font_is_used_and_loads(script, bold, monkeypatch):
    monkeypatch.delenv(f"CAVEAT_FONT_{script.upper()}" + ("_BOLD" if bold else ""), raising=False)
    path = Path(find_font(script, bold))
    assert path.parent == BUNDLED
    ImageFont.truetype(str(path), 24)
