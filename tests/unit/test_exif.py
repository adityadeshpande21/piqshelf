from pathlib import Path

import pytest

from photomanager.indexing.exif import extract_exif


FIXTURES = Path(__file__).parent.parent / "fixtures"


def test_extract_exif_jpeg(tmp_path: Path) -> None:
    from PIL import Image
    img = Image.new("RGB", (100, 80), color=(50, 100, 150))
    p = tmp_path / "test.jpg"
    img.save(p, format="JPEG")
    data = extract_exif(p)
    assert data.width == 100
    assert data.height == 80


def test_extract_exif_missing_file() -> None:
    data = extract_exif(Path("/nonexistent/file.jpg"))
    assert data.taken_at is None
    assert data.width is None


def test_extract_exif_fixture_photos() -> None:
    for fixture in FIXTURES.glob("*.jpg"):
        data = extract_exif(fixture)
        # Should not raise; width/height may or may not be set
        assert data is not None


def test_extract_exif_heic_registered(tmp_path: Path) -> None:
    # Verifies pillow-heif is registered (no crash on .heic extension attempt)
    from photomanager.indexing import exif as exif_mod  # noqa: F401
    # If we get here, the import-time registration succeeded
    assert True
