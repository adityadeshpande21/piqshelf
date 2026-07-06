from pathlib import Path

from PIL import Image

from photomanager.config.constants import THUMB_SIZE
from photomanager.indexing.thumbnails import generate_thumbnail


def test_generate_thumbnail(tmp_path: Path) -> None:
    src = tmp_path / "photo.jpg"
    Image.new("RGB", (2000, 1500), color=(200, 100, 50)).save(src, format="JPEG")

    thumbs_dir = tmp_path / "thumbs"
    content_hash = "abcdef1234567890" * 4

    thumb_path = generate_thumbnail(src, thumbs_dir, content_hash)

    assert Path(thumb_path).exists()
    with Image.open(thumb_path) as thumb:
        assert thumb.width <= THUMB_SIZE[0]
        assert thumb.height <= THUMB_SIZE[1]
        assert thumb.format == "JPEG"


def test_generate_thumbnail_idempotent(tmp_path: Path) -> None:
    src = tmp_path / "photo.jpg"
    Image.new("RGB", (400, 300)).save(src, format="JPEG")

    thumbs_dir = tmp_path / "thumbs"
    content_hash = "deadbeef" * 8

    path1 = generate_thumbnail(src, thumbs_dir, content_hash)
    mtime1 = Path(path1).stat().st_mtime_ns

    path2 = generate_thumbnail(src, thumbs_dir, content_hash)
    mtime2 = Path(path2).stat().st_mtime_ns

    assert path1 == path2
    assert mtime1 == mtime2  # file not regenerated
