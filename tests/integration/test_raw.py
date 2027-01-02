"""Camera RAW files: read, shown, printed, and kept together with the JPEG of the same shot."""

import threading
from datetime import timedelta
from pathlib import Path

import numpy as np
import pytest
from PIL import Image
from raw_files import TAKEN, picture, write_cr3, write_dng, write_jpeg

from photomanager.config.settings import Settings
from photomanager.data.connection import get_write_connection
from photomanager.data.photo_repository import PhotoRepository
from photomanager.data.scan_repository import ScanRepository
from photomanager.data.schema import ensure_schema
from photomanager.domain.entities import Photo
from photomanager.domain.enums import PhotoStatus
from photomanager.domain.jobs import JobKind, JobProgress, JobState
from photomanager.indexing.exif import extract_exif
from photomanager.indexing.sync import run_sync
from photomanager.services.photos import raw_files_of
from photomanager.system.images import open_upright


class Shelf:
    def __init__(self, folder: Path) -> None:
        self.photos = folder / "photos"
        self.photos.mkdir()
        self.settings = Settings(data_dir=folder / "mac")
        self.settings.app_data_dir.mkdir()
        self.conn = get_write_connection(self.settings.db_path)
        ensure_schema(self.conn)
        self.repo = PhotoRepository(self.conn)

    def scan(self) -> list[Photo]:
        go = threading.Event()
        go.set()
        run_sync(self.photos, self.repo, self.settings, JobProgress(kind=JobKind.SCAN, state=JobState.RUNNING), go)
        ids = self.conn.execute("SELECT id FROM photo WHERE status = 'indexed' ORDER BY id").fetchall()
        return [p for r in ids if (p := self.repo.get(r[0])) is not None]


@pytest.fixture
def shelf(tmp_path: Path) -> Shelf:
    return Shelf(tmp_path)


def test_reads_a_canon_cr3(tmp_path: Path) -> None:
    exif = extract_exif(write_cr3(tmp_path / "IMG_0001.CR3", turned=8))
    assert (exif.taken_at and exif.taken_at.replace(tzinfo=None), exif.camera) == (TAKEN, "Canon EOS R6")
    assert (exif.latitude, exif.longitude) == (pytest.approx(18.52), pytest.approx(73.85))
    assert (exif.width, exif.height) == (200, 300)  # the camera was held upright
    seen = open_upright(tmp_path / "IMG_0001.CR3")
    red, _, blue = seen.getpixel((100, 20))  # type: ignore[misc]
    assert seen.size == (200, 300) and blue > red


def test_a_small_jpeg_inside_is_enough_for_the_screen_but_not_for_a_print(tmp_path: Path) -> None:
    file = write_dng(tmp_path / "a.dng", preview_width=90)
    assert open_upright(file, at_least=50).size == (90, 60)
    full = open_upright(file)
    assert full.size == (300, 200)
    assert (extract_exif(file).width, extract_exif(file).height) == (300, 200)
    # Worked out from the sensor, and still in the colours of the JPEG.
    off = np.abs(np.asarray(full, float) - np.asarray(picture(), float))[10:-10, 10:-10]
    assert off.mean() < 12


def test_raw_photos_are_scanned_and_get_a_thumbnail(shelf: Shelf) -> None:
    write_cr3(shelf.photos / "IMG_0001.CR3")
    write_dng(shelf.photos / "L1000.DNG")
    (shelf.photos / "broken.NEF").write_bytes(b"II*\0" + bytes(500))
    photos = shelf.scan()
    assert sorted(p.filename for p in photos) == ["IMG_0001.CR3", "L1000.DNG"]
    for photo in photos:
        with Image.open(str(photo.thumb_path)) as thumb:
            assert thumb.size[0] > thumb.size[1]
    assert [Path(p).name for p in ScanRepository(shelf.conn).problem_paths(None)] == ["broken.NEF"]


@pytest.mark.parametrize("folders", [("", ""), ("RAW", "JPG")])
def test_raw_and_jpeg_of_one_shot_are_one_photo(shelf: Shelf, folders: tuple[str, str]) -> None:
    raw, jpg = (shelf.photos / f for f in folders)
    raw.mkdir(exist_ok=True)
    jpg.mkdir(exist_ok=True)
    write_cr3(raw / "IMG_0001.CR3")
    write_jpeg(jpg / "IMG_0001.JPG")
    photos = shelf.scan()
    assert [p.filename for p in photos] == ["IMG_0001.JPG"]
    assert raw_files_of(photos[0], shelf.repo) == [raw / "IMG_0001.CR3"]
    assert shelf.scan() == photos  # nothing to do the second time

    shelf.repo.set_favorite(photos[0].id, True)
    (jpg / "IMG_0001.JPG").unlink()
    (left,) = shelf.scan()
    assert (left.id, left.filename, left.favorite) == (photos[0].id, "IMG_0001.CR3", True)


def test_a_jpeg_made_later_takes_the_place_of_its_raw_photo(shelf: Shelf) -> None:
    write_cr3(shelf.photos / "IMG_0001.CR3")
    (before,) = shelf.scan()
    shelf.repo.set_favorite(before.id, True)
    write_jpeg(shelf.photos / "IMG_0001.jpg", image=picture().convert("L").convert("RGB"))
    (now,) = shelf.scan()
    assert (now.id, now.filename, now.favorite) == (before.id, "IMG_0001.jpg", True)

    # Edited once more: still one photo.
    write_jpeg(shelf.photos / "IMG_0001.jpg", image=picture(600, 400))
    (edited,) = shelf.scan()
    assert (edited.id, edited.width, edited.status) == (before.id, 600, PhotoStatus.INDEXED)
    assert raw_files_of(edited, shelf.repo) == [shelf.photos / "IMG_0001.CR3"]


def test_the_same_name_is_not_enough(shelf: Shelf) -> None:
    write_cr3(shelf.photos / "IMG_0001.CR3")
    write_jpeg(shelf.photos / "IMG_0001.JPG", taken=TAKEN + timedelta(days=3))  # from a phone
    write_cr3(shelf.photos / "IMG_0002.CR3", taken=TAKEN + timedelta(seconds=9))
    write_jpeg(shelf.photos / "IMG_0002.JPG", taken=TAKEN + timedelta(seconds=9), camera="iPhone 15")
    assert len(shelf.scan()) == 4
