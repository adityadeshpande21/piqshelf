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
