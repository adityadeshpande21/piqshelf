import shutil
from pathlib import Path

import pytest

from photomanager.ai.null_provider import NullTagger
from photomanager.config.settings import Settings
from photomanager.data.connection import get_write_connection
from photomanager.data.photo_repository import PhotoRepository
from photomanager.data.schema import ensure_schema
from photomanager.data.tag_repository import TagRepository
from photomanager.domain.enums import PhotoStatus, TagSource
from photomanager.indexing.pipeline import process_file
from photomanager.indexing.scanner import scan_tree

FIXTURES = Path(__file__).parent.parent / "fixtures"


class StubTagger:
    """TaggerProvider returning a fixed set of tags, for exercising auto-tag persistence."""

    def __init__(self, tags: list[str]) -> None:
        self._tags = tags

    def tag(self, image_path: Path) -> list[str]:
        return list(self._tags)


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


def test_pipeline_regenerates_missing_thumbnail(
    photo_library: Path, settings: Settings, repo: PhotoRepository
) -> None:
    conn = get_write_connection(settings.db_path)
    tagger = NullTagger()

    path = next(scan_tree(photo_library))
    photo = process_file(path, repo, tagger, settings, conn)
    assert photo.thumb_path is not None

    # Simulate clearing the thumbs dir (e.g. to rebuild at a new THUMB_SIZE)
    Path(photo.thumb_path).unlink()

    again = process_file(path, repo, tagger, settings, conn)
    assert again.thumb_path is not None
    assert Path(again.thumb_path).exists()
    conn.close()


def test_pipeline_persists_auto_tags_when_tag_repo_provided(
    photo_library: Path, settings: Settings, repo: PhotoRepository
) -> None:
    conn = get_write_connection(settings.db_path)
    tagger = StubTagger(["beach", "sunset"])
    tag_repo = TagRepository(conn)

    path = next(scan_tree(photo_library))
    photo = process_file(path, repo, tagger, settings, conn, tag_repo)

    tags = tag_repo.tags_for(photo.id)
    assert {t.name_lower for t in tags} == {"beach", "sunset"}
    for tag in tags:
        assert tag_repo.source_for(photo.id, tag.id) == TagSource.AUTO

    conn.close()


def test_pipeline_without_tag_repo_does_not_persist_tags(
    photo_library: Path, settings: Settings, repo: PhotoRepository
) -> None:
    conn = get_write_connection(settings.db_path)
    tagger = StubTagger(["beach"])

    path = next(scan_tree(photo_library))
    photo = process_file(path, repo, tagger, settings, conn)

    tag_repo = TagRepository(conn)
    assert tag_repo.tags_for(photo.id) == []
    conn.close()


def test_pipeline_respects_tag_suppression(
    photo_library: Path, settings: Settings, repo: PhotoRepository
) -> None:
    conn = get_write_connection(settings.db_path)
    tagger = StubTagger(["beach"])
    tag_repo = TagRepository(conn)

    path = next(scan_tree(photo_library))

    # First pass: auto-tag gets added, then the user removes + suppresses it.
    photo = process_file(path, repo, tagger, settings, conn, tag_repo)
    beach_tag = tag_repo.get_or_create("beach")
    tag_repo.remove(photo.id, beach_tag.id)
    tag_repo.suppress(photo.id, beach_tag.id)

    # Force reprocessing (bypass the fast-path) and re-run through the pipeline.
    repo.set_status(photo.id, PhotoStatus.PENDING)
    process_file(path, repo, tagger, settings, conn, tag_repo)

    assert tag_repo.tags_for(photo.id) == []
    conn.close()
