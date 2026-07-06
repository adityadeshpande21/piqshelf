import shutil
import threading
import time
from pathlib import Path

import numpy as np
import pytest

from photomanager.ai.null_provider import NullTagger
from photomanager.config.settings import Settings
from photomanager.data.connection import get_write_connection
from photomanager.data.photo_repository import PhotoRepository
from photomanager.data.schema import ensure_schema
from photomanager.domain.enums import JobKind, JobState
from photomanager.domain.jobs import JobProgress
from photomanager.indexing.embed_pipeline import run_embedding_pass
from photomanager.indexing.pipeline import process_file

FIXTURES = Path(__file__).parent.parent / "fixtures"


class FakeEmbedder:
    def __init__(self) -> None:
        self.call_count = 0

    def embed_image(self, image_path: Path) -> bytes:
        self.call_count += 1
        return np.zeros(8, dtype=np.float32).tobytes()

    def embed_text(self, query: str) -> bytes:
        raise NotImplementedError


class BlockingEmbedder:
    """Embedder that pauses briefly per call so a test thread can exercise pause_event."""

    def embed_image(self, image_path: Path) -> bytes:
        time.sleep(0.05)
        return np.zeros(8, dtype=np.float32).tobytes()

    def embed_text(self, query: str) -> bytes:
        raise NotImplementedError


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
def repo(settings: Settings) -> PhotoRepository:
    conn = get_write_connection(settings.db_path)
    ensure_schema(conn)
    return PhotoRepository(conn)


def _index_fixtures(photo_library: Path, repo: PhotoRepository, settings: Settings) -> None:
    tagger = NullTagger()
    for path in photo_library.glob("*.jpg"):
        process_file(path, repo, tagger, settings, repo._conn)


def test_embedding_pass_embeds_all_indexed_photos(
    photo_library: Path, repo: PhotoRepository, settings: Settings
) -> None:
    _index_fixtures(photo_library, repo, settings)

    embedder = FakeEmbedder()
    progress = JobProgress(kind=JobKind.EMBED, state=JobState.RUNNING)
    pause = threading.Event()
    pause.set()

    run_embedding_pass(repo, embedder, progress, pause)

    row_count = repo._conn.execute(
        "SELECT COUNT(*) FROM photo WHERE embedding IS NOT NULL"
    ).fetchone()[0]
    total = repo._conn.execute("SELECT COUNT(*) FROM photo").fetchone()[0]
    assert row_count == total
    assert row_count > 0
    assert progress.done == total


def test_embedding_pass_is_idempotent(
    photo_library: Path, repo: PhotoRepository, settings: Settings
) -> None:
    _index_fixtures(photo_library, repo, settings)

    embedder = FakeEmbedder()
    progress = JobProgress(kind=JobKind.EMBED, state=JobState.RUNNING)
    pause = threading.Event()
    pause.set()
    run_embedding_pass(repo, embedder, progress, pause)
    first_call_count = embedder.call_count

    # Second pass: embedding IS NOT NULL for everything now, so no new work.
    progress2 = JobProgress(kind=JobKind.EMBED, state=JobState.RUNNING)
    run_embedding_pass(repo, embedder, progress2, pause)

    assert embedder.call_count == first_call_count
    assert progress2.total == 0
    assert progress2.done == 0


def test_embedding_pass_blocks_while_paused(
    photo_library: Path, repo: PhotoRepository, settings: Settings
) -> None:
    _index_fixtures(photo_library, repo, settings)

    embedder = BlockingEmbedder()
    progress = JobProgress(kind=JobKind.EMBED, state=JobState.RUNNING)
    pause = threading.Event()
    pause.clear()  # start paused

    thread = threading.Thread(target=run_embedding_pass, args=(repo, embedder, progress, pause))
    thread.start()

    time.sleep(0.2)
    assert progress.done == 0  # blocked before processing any row

    pause.set()  # resume
    thread.join(timeout=5.0)

    assert not thread.is_alive()
    assert progress.done == progress.total
