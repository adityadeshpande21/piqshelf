from __future__ import annotations

import os
import threading
import time
from collections.abc import Callable
from pathlib import Path

from photomanager.ai.protocols import EmbedderProvider, TaggerProvider
from photomanager.config.constants import SCAN_CURSOR_KEY
from photomanager.config.settings import Settings
from photomanager.data.connection import get_write_connection
from photomanager.data.photo_repository import PhotoRepository
from photomanager.data.schema import ensure_schema
from photomanager.data.tag_repository import TagRepository
from photomanager.domain.enums import JobKind, PhotoStatus
from photomanager.domain.jobs import JobProgress
from photomanager.indexing.embed_pipeline import run_embedding_pass
from photomanager.indexing.pipeline import process_file
from photomanager.indexing.scanner import scan_tree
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
    settings: Settings,
    repo: PhotoRepository,
    tagger: TaggerProvider,
    runner: JobRunner,
    write_conn_factory: type | None = None,
) -> None:
    if runner.is_running():
        return

    def _scan_job(progress: JobProgress, pause_event: threading.Event) -> None:
        assert settings.source_path is not None
        root = settings.source_path

        # Collect all files first for a total count
        all_files = list(scan_tree(root))
        progress.total = len(all_files)

        # Resume from cursor if set
        cursor = repo.get_app_state(SCAN_CURSOR_KEY)
        cursor_path = Path(cursor) if cursor else None

        skip = cursor_path is not None
        start_time = time.monotonic()

        write_conn = get_write_connection(settings.db_path)
        repo_w = PhotoRepository(write_conn)
        tag_repo_w = TagRepository(write_conn)

        try:
            for i, file_path in enumerate(all_files):
                # Wait while paused
                pause_event.wait()

                if skip:
                    if str(file_path) == str(cursor_path):
                        skip = False
                    continue

                progress.current_file = file_path.name
                try:
                    process_file(file_path, repo_w, tagger, settings, write_conn, tag_repo_w)
                except Exception:
                    progress.error_count += 1
                    repo_w.set_status(
                        (repo_w.by_path(file_path) or type("_", (), {"id": -1})()).id,  # type: ignore[attr-defined]
                        PhotoStatus.ERROR,
                    )

                progress.done = i + 1
                repo_w.set_app_state(SCAN_CURSOR_KEY, str(file_path))

                elapsed = time.monotonic() - start_time
                if progress.done > 0:
                    progress.eta_seconds = (
                        elapsed / progress.done * (progress.total - progress.done)
                    )

        finally:
            write_conn.close()
            # Clear cursor on full completion
            if progress.done == progress.total:
                repo.set_app_state(SCAN_CURSOR_KEY, "")

    runner.submit(_scan_job, JobKind.SCAN)


def pause_indexing(runner: JobRunner) -> None:
    runner.pause()


def resume_indexing(runner: JobRunner) -> None:
    runner.resume()


def sync_now(
    settings: Settings,
    repo: PhotoRepository,
    tagger: TaggerProvider,
    runner: JobRunner,
) -> None:
    if runner.is_running():
        return
    assert settings.source_path is not None

    def _sync_job(progress: JobProgress, pause_event: threading.Event) -> None:
        write_conn = get_write_connection(settings.db_path)
        repo_w = PhotoRepository(write_conn)
        tag_repo_w = TagRepository(write_conn)
        try:
            run_sync(
                settings.source_path,  # type: ignore[arg-type]
                repo_w,
                tagger,
                settings,
                progress,
                pause_event,
                tag_repo_w,
            )
        finally:
            write_conn.close()

    runner.submit(_sync_job, JobKind.SYNC)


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
