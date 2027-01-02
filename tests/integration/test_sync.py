import os
import shutil
import threading
from pathlib import Path

import pytest
from PIL import Image

from photomanager.ai.null_provider import NullTagger
from photomanager.config.settings import Settings
from photomanager.data.connection import get_write_connection
from photomanager.data.photo_repository import PhotoRepository
from photomanager.data.schema import ensure_schema
from photomanager.data.tag_repository import TagRepository
from photomanager.domain.enums import PhotoStatus, TagSource
from photomanager.domain.jobs import JobKind, JobProgress, JobState
from photomanager.indexing.pipeline import process_file
from photomanager.indexing.sync import run_sync

FIXTURES = Path(__file__).parent.parent / "fixtures"


@pytest.fixture
def photo_library(tmp_path: Path) -> Path:
    lib = tmp_path / "photos"
    lib.mkdir()
    for f in FIXTURES.glob("*.jpg"):
        shutil.copy(f, lib / f.name)
    return lib


@pytest.fixture
def settings(tmp_path: Path, photo_library: Path) -> Settings:
    s = Settings(source_path=photo_library)
    s.photoindex_dir.mkdir(parents=True, exist_ok=True)
    s.thumbs_dir.mkdir(parents=True, exist_ok=True)
    return s


@pytest.fixture
def write_conn(settings: Settings):
    conn = get_write_connection(settings.db_path)
    ensure_schema(conn)
    return conn


@pytest.fixture
def repo(write_conn) -> PhotoRepository:
    return PhotoRepository(write_conn)


def _do_sync(root, repo, settings):
    tagger = NullTagger()
    progress = JobProgress(kind=JobKind.SYNC, state=JobState.RUNNING)
    pause = threading.Event()
    pause.set()
    run_sync(root, repo, tagger, settings, progress, pause)


def _initial_index(photo_library, repo, settings):
    """Index all fixture photos using the caller's repo/connection."""
    tagger = NullTagger()
    for path in photo_library.glob("*.jpg"):
        process_file(path, repo, tagger, settings, repo._conn)


def test_sync_detects_new_file(photo_library: Path, repo: PhotoRepository, settings: Settings, write_conn) -> None:
    _initial_index(photo_library, repo, settings)

    # Add a new file
    new_file = photo_library / "new_photo.jpg"
    Image.new("RGB", (100, 100), color=(0, 128, 255)).save(new_file, format="JPEG")

    _do_sync(photo_library, repo, settings)

    found = repo.by_path(new_file)
    assert found is not None
    assert found.status == PhotoStatus.INDEXED


def test_sync_marks_missing(photo_library: Path, repo: PhotoRepository, settings: Settings, write_conn) -> None:
    _initial_index(photo_library, repo, settings)

    # Remove one file
    targets = list(photo_library.glob("*.jpg"))
    assert targets
    removed = targets[0]
    removed_path = removed
    removed.unlink()

    _do_sync(photo_library, repo, settings)

    found = repo.by_path(removed_path)
    assert found is not None
    assert found.status == PhotoStatus.MISSING


def test_sync_move_preserves_tags(photo_library: Path, repo: PhotoRepository, settings: Settings, write_conn) -> None:
    _initial_index(photo_library, repo, settings)

    # Tag a photo
    files = list(photo_library.glob("*.jpg"))
    photo = repo.by_path(files[0])
    assert photo is not None

    tag_repo = TagRepository(write_conn)
    tag = tag_repo.get_or_create("vacation")
    tag_repo.add(photo.id, tag.id, TagSource.MANUAL)

    # Move it to a subfolder
    sub = photo_library / "sub"
    sub.mkdir()
    new_path = sub / files[0].name
    shutil.move(str(files[0]), new_path)

    _do_sync(photo_library, repo, settings)

    # Same photo id, new path, tags intact
    moved = repo.by_path(new_path)
    assert moved is not None
    assert moved.id == photo.id
    assert moved.status == PhotoStatus.INDEXED
    tags = tag_repo.tags_for(photo.id)
    assert any(t.name_lower == "vacation" for t in tags)


def _photo(path: Path, color: tuple[int, int, int], taken: str | None = None) -> Path:
    exif = Image.Exif()
    if taken:
        exif.get_ifd(0x8769)[36867] = taken
    Image.new("RGB", (120, 80), color).save(path, exif=exif)
    return path


def _paths(repo: PhotoRepository, root: Path) -> dict[str, str]:
    rows = repo._conn.execute("SELECT path, status FROM photo").fetchall()
    return {Path(r["path"]).relative_to(root).as_posix(): r["status"] for r in rows}


def _mark(repo: PhotoRepository, photo_id: int) -> None:
    repo.set_favorite(photo_id, True)
    tags = TagRepository(repo._conn)
    tags.add(photo_id, tags.get_or_create("keep").id, TagSource.MANUAL)
    repo._conn.execute("UPDATE photo SET embedding = x'00' WHERE id = ?", (photo_id,))


def _is_marked(repo: PhotoRepository, photo_id: int) -> bool:
    photo = repo.get(photo_id)
    tags = TagRepository(repo._conn).tags_for(photo_id)
    return photo is not None and photo.favorite and [t.name for t in tags] == ["keep"]


def test_edited_photo_keeps_its_tags(tmp_path: Path, repo: PhotoRepository, settings: Settings) -> None:
    root = tmp_path / "photos"
    p = _photo(root / "edit.jpg", (200, 0, 0), "2024:01:01 10:00:00")
    _do_sync(root, repo, settings)
    before = repo.by_path(p)
    assert before is not None
    _mark(repo, before.id)

    _photo(p, (0, 200, 0), "2024:01:01 10:00:00")
    os.utime(p, (1, 1))
    _do_sync(root, repo, settings)

    after = repo.by_path(p)
    assert after is not None
    assert after.id == before.id and after.content_hash != before.content_hash
    assert _is_marked(repo, after.id)
    assert after.embedding is None  # the picture changed, so it is described again
    assert repo._conn.execute("SELECT COUNT(*) FROM photo WHERE filename='edit.jpg'").fetchone()[0] == 1


def test_different_photo_with_the_same_name(tmp_path: Path, repo: PhotoRepository, settings: Settings) -> None:
    root = tmp_path / "photos"
    p = _photo(root / "IMG_1.jpg", (200, 0, 0), "2024:01:01 10:00:00")
    _do_sync(root, repo, settings)
    before = repo.by_path(p)
    assert before is not None
    _mark(repo, before.id)

    _photo(p, (0, 200, 0), "2025:06:06 10:00:00")
    os.utime(p, (1, 1))
    _do_sync(root, repo, settings)

    old = repo.get(before.id)
    new = repo._conn.execute("SELECT id FROM photo WHERE path=? AND status='indexed'", (str(p),)).fetchall()
    assert old is not None and old.status == PhotoStatus.MISSING and _is_marked(repo, before.id)
    assert len(new) == 1 and new[0]["id"] != before.id and not _is_marked(repo, new[0]["id"])


def test_copies_are_reported_and_steady(tmp_path: Path, repo: PhotoRepository, settings: Settings) -> None:
    root = tmp_path / "photos"
    a = _photo(root / "a.jpg", (9, 9, 9))
    (root / "sub").mkdir()
    b = root / "sub" / "b.jpg"
    shutil.copy2(a, b)
    _do_sync(root, repo, settings)
    first = _paths(repo, root)
    _do_sync(root, repo, settings)
    assert _paths(repo, root) == first
    [group] = repo.duplicates()
    assert {p.path for p in group} == {a, b}

    # the indexed file goes: the copy takes over, with the same id
    photo = group[0]
    _mark(repo, photo.id)
    photo.path.unlink()
    _do_sync(root, repo, settings)
    now = repo.get(photo.id)
    assert now is not None
    assert now.path == group[1].path and now.status == PhotoStatus.INDEXED and _is_marked(repo, photo.id)
    assert repo.duplicates() == []


def test_photo_that_comes_back(tmp_path: Path, repo: PhotoRepository, settings: Settings) -> None:
    root = tmp_path / "photos"
    p = _photo(root / "a.jpg", (9, 9, 9))
    _do_sync(root, repo, settings)
    photo = repo.by_path(p)
    assert photo is not None
    _mark(repo, photo.id)
    for back_to in (p, root / "elsewhere.jpg"):
        away = tmp_path / "away.jpg"
        shutil.move(repo.get(photo.id).path, away)  # type: ignore[union-attr]
        _do_sync(root, repo, settings)
        assert repo.get(photo.id).status == PhotoStatus.MISSING  # type: ignore[union-attr]
        shutil.move(away, back_to)
        _do_sync(root, repo, settings)
        now = repo.get(photo.id)
        assert now is not None
        assert (now.status, now.path) == (PhotoStatus.INDEXED, back_to) and _is_marked(repo, photo.id)


def test_photos_from_an_older_version_are_read_again(
    tmp_path: Path, repo: PhotoRepository, settings: Settings
) -> None:
    root = tmp_path / "photos"
    exif = Image.Exif()
    exif[274] = 6
    upright = Image.new("RGB", (1200, 800), (0, 0, 200))
    upright.rotate(90, expand=True).save(root / "turned.jpg", exif=exif)
    _do_sync(root, repo, settings)
    photo = repo.by_path(root / "turned.jpg")
    assert photo is not None and photo.thumb_path is not None
    _mark(repo, photo.id)
    # what the older version left behind
    Image.new("RGB", (341, 512)).save(photo.thumb_path)
    repo._conn.execute("UPDATE photo SET meta_version=0, width=800, height=1200")
    repo._conn.commit()
    assert repo.outdated_count() > 0

    _do_sync(root, repo, settings)
    assert repo.outdated_count() == 0
    now = repo.get(photo.id)
    assert now is not None and (now.width, now.height) == (1200, 800) and _is_marked(repo, photo.id)
    assert now.embedding is not None  # same picture: no need to describe it again
    with Image.open(now.thumb_path) as thumb:  # type: ignore[arg-type]
        assert thumb.size == (512, 341)


def test_unplugged_drive_marks_nothing_missing(
    photo_library: Path, repo: PhotoRepository, settings: Settings
) -> None:
    _do_sync(photo_library, repo, settings)
    before = _paths(repo, photo_library)
    with pytest.raises(OSError):
        _do_sync(photo_library / "not-there", repo, settings)
    assert _paths(repo, photo_library) == before
