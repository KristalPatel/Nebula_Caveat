from perception.intake import inspect


def test_missing_and_empty(tmp_path):
    assert not inspect(tmp_path / "nope.pdf").ok
    f = tmp_path / "empty.pdf"
    f.write_bytes(b"")
    r = inspect(f)
    assert not r.ok and "empty" in r.reason


def test_renamed_exe_and_text(tmp_path):
    f = tmp_path / "notice.pdf"
    f.write_bytes(b"MZ\x90\x00" + b"\x00" * 100)
    assert "program file" in inspect(f).reason
    g = tmp_path / "notes.txt"
    g.write_text("hello")
    assert "Unsupported" in inspect(g).reason


def test_corrupt_pdf_and_image(tmp_path):
    f = tmp_path / "bad.pdf"
    f.write_bytes(b"%PDF-1.4 this is not really a pdf")
    assert not inspect(f).ok
    g = tmp_path / "bad.png"
    g.write_bytes(b"\x89PNG\r\n\x1a\n" + b"junk" * 20)
    assert "corrupt" in inspect(g).reason


def test_same_content_same_hash(tmp_path):
    a, b = tmp_path / "a.png", tmp_path / "b.png"
    from PIL import Image
    Image.new("RGB", (20, 20), "white").save(a)
    b.write_bytes(a.read_bytes())
    ra, rb = inspect(a), inspect(b)
    assert ra.ok and ra.sha256 == rb.sha256
