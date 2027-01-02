from __future__ import annotations

import os
import threading
from collections.abc import Callable
from pathlib import Path

from photomanager.ai.protocols import EmbedderProvider, TaggerProvider
from photomanager.config.constants import SCAN_CURSOR_KEY
from photomanager.config.settings import Settings
from photomanager.data.connection import get_write_connection
from photomanager.data.photo_repository import PhotoRepository
from photomanager.data.schema import ensure_schema
from photomanager.data.tag_repository import TagRepository
from photomanager.domain.enums import JobKind
from photomanager.domain.jobs import JobProgress
from photomanager.indexing.embed_pipeline import run_embedding_pass
from photomanager.indexing.sync import run_sync
from photomanager.system.job_runner import JobRunner


def choose_source(path: Path, settings: Settings) -> None:
    if not path.is_dir():
        raise ValueError(f"Not a directory: {path}")
    if not os.access(path, os.R_OK):
        raise PermissionError(f"Cannot read directory: {path}")

    settings.source_path = path
    settings.save()

    settings.photoindex_dir.mkdir(parents=True, exist_ok=True)
    settings.thumbs_dir.mkdir(parents=True, exist_ok=True)
    settings.prints_dir.mkdir(parents=True, exist_ok=True)

    conn = get_write_connection(settings.db_path)
    ensure_schema(conn)
    conn.close()


def current_source(settings: Settings) -> Path | None:
    return settings.source_path


def set_dark_mode(value: bool | None, settings: Settings) -> None:
    settings.dark_mode = value
    settings.save()


def set_models_dir(path: Path, settings: Settings) -> None:
    if not path.is_dir():
        raise ValueError(f"Not a directory: {path}")
    if not os.access(path, os.R_OK):
        raise PermissionError(f"Cannot read directory: {path}")

    settings.models_dir_override = path
    settings.save()


def source_connected(settings: Settings) -> bool:
    source = settings.source_path
    if source is None:
        return False
    try:
        return source.exists() and source.is_dir()
    except OSError:
        return False


def index_exists(settings: Settings) -> bool:
    """False if the source folder is connected but its .piqshelf index is
    missing (e.g. deleted by hand) -- distinct from source_connected, which
    only checks the photos folder itself."""
    return settings.source_path is not None and settings.db_path.exists()


def start_indexing(
    settings: Settings, repo: PhotoRepository, tagger: TaggerProvider, runner: JobRunner
) -> None:
    """The first scan of a folder. Choosing a folder that was scanned before only picks up
    what changed."""
    _submit_sync(settings, tagger, runner, JobKind.SCAN)


def resume_pending(
    settings: Settings, repo: PhotoRepository, tagger: TaggerProvider, runner: JobRunner
) -> bool:
    """Called at launch: finishes a scan that was interrupted, and reads photos again that
    an older version of the app read incompletely."""
    if runner.is_running():
        return False
    if not repo.get_app_state(SCAN_CURSOR_KEY) and not repo.outdated_count():
        return False
    _submit_sync(settings, tagger, runner, JobKind.SYNC)
    return True


def pause_indexing(runner: JobRunner) -> None:
    runner.pause()


def resume_indexing(runner: JobRunner) -> None:
    runner.resume()


def sync_now(
    settings: Settings, repo: PhotoRepository, tagger: TaggerProvider, runner: JobRunner
) -> None:
    _submit_sync(settings, tagger, runner, JobKind.SYNC)


def _submit_sync(
    settings: Settings, tagger: TaggerProvider, runner: JobRunner, kind: JobKind
) -> None:
    if runner.is_running():
        return
    assert settings.source_path is not None
    root = settings.source_path

    def _sync_job(progress: JobProgress, pause_event: threading.Event) -> None:
        write_conn = get_write_connection(settings.db_path)
        try:
            run_sync(
                root,
                PhotoRepository(write_conn),
                tagger,
                settings,
                progress,
                pause_event,
                TagRepository(write_conn),
            )
        finally:
            write_conn.close()

    runner.submit(_sync_job, kind)


def job_status(runner: JobRunner) -> JobProgress:
    return runner.status()


def prepare_semantic_search(
    settings: Settings,
    repo: PhotoRepository,
    embedder: EmbedderProvider,
    runner: JobRunner,
    on_done: Callable[[], None] | None = None,
) -> None:
    if runner.is_running():
        return

    def _embed_job(progress: JobProgress, pause_event: threading.Event) -> None:
        write_conn = get_write_connection(settings.db_path)
        repo_w = PhotoRepository(write_conn)
        try:
            run_embedding_pass(repo_w, embedder, progress, pause_event)
        finally:
            write_conn.close()
            if on_done is not None:
                on_done()

    runner.submit(_embed_job, JobKind.EMBED)
