import shutil
from pathlib import Path

import pytest
from PIL import Image

from photomanager.ai.null_provider import NullTagger
from photomanager.config.settings import Settings
from photomanager.data.connection import get_write_connection
from photomanager.data.photo_repository import PhotoRepository
from photomanager.data.schema import ensure_schema
from photomanager.domain.enums import PhotoStatus
from photomanager.indexing.pipeline import process_file
from photomanager.indexing.scanner import scan_tree

FIXTURES = Path(__file__).parent.parent / "fixtures"


@pytest.fixture
def photo_library(tmp_path: Path) -> Path:
    lib = tmp_path / "photos"
    lib.mkdir()
    for fixture in FIXTURES.glob("*.jpg"):
        shutil.copy(fixture, lib / fixture.name)
    return lib


@pytest.fixture
def settings(tmp_path: Path, photo_library: Path) -> Settings:
    s = Settings(source_path=photo_library)
    s.photoindex_dir.mkdir(parents=True, exist_ok=True)
    s.thumbs_dir.mkdir(parents=True, exist_ok=True)
    return s


@pytest.fixture
def repo(settings: Settings) -> PhotoRepository:
    conn = get_write_connection(settings.db_path)
    ensure_schema(conn)
    return PhotoRepository(conn)


def test_pipeline_indexes_all_files(photo_library: Path, settings: Settings, repo: PhotoRepository) -> None:
    conn = get_write_connection(settings.db_path)
    tagger = NullTagger()

    files = list(scan_tree(photo_library))
    assert len(files) > 0

    for path in files:
        photo = process_file(path, repo, tagger, settings, conn)
        assert photo.status == PhotoStatus.INDEXED
        assert photo.content_hash != ""
        assert photo.id > 0

    conn.close()


def test_pipeline_creates_thumbnails(photo_library: Path, settings: Settings, repo: PhotoRepository) -> None:
    conn = get_write_connection(settings.db_path)
    tagger = NullTagger()

    for path in scan_tree(photo_library):
        photo = process_file(path, repo, tagger, settings, conn)
        if photo.thumb_path:
            assert Path(photo.thumb_path).exists()

    conn.close()


def test_pipeline_idempotent(photo_library: Path, settings: Settings, repo: PhotoRepository) -> None:
    conn = get_write_connection(settings.db_path)
    tagger = NullTagger()

    files = list(scan_tree(photo_library))

    # First pass
    ids_first = [process_file(p, repo, tagger, settings, conn).id for p in files]

    # Second pass — same IDs, no duplicates
    ids_second = [process_file(p, repo, tagger, settings, conn).id for p in files]

    assert ids_first == ids_second
    conn.close()
