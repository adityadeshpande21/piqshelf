from __future__ import annotations

import os
import sqlite3
import threading
from collections.abc import Callable
from pathlib import Path

from photomanager.ai.protocols import EmbedderProvider, FaceProvider, TaggerProvider
from photomanager.config.constants import FACES_SORTED_KEY, FACES_STALE_KEY
from photomanager.config.settings import Settings
from photomanager.data.connection import get_write_connection
from photomanager.data.legacy_import import import_legacy
from photomanager.data.photo_repository import PhotoRepository
from photomanager.data.source_repository import SourceRepository
from photomanager.data.tag_repository import TagRepository
from photomanager.domain.entities import Source
from photomanager.domain.enums import JobKind
from photomanager.domain.jobs import JobProgress
from photomanager.indexing.embed_pipeline import run_embedding_pass
from photomanager.indexing.sync import run_sync
from photomanager.services import people as people_svc
from photomanager.services import sources as sources_svc
from photomanager.system.job_runner import JobRunner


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


def start_indexing(
    settings: Settings,
    repo: PhotoRepository,
    tagger: TaggerProvider,
    runner: JobRunner,
    finder: FaceProvider | None = None,
) -> None:
    """The first scan of a folder that was just added. Other folders only get what changed."""
    _submit_sync(settings, tagger, runner, JobKind.SCAN, finder)


def resume_pending(
    settings: Settings,
    repo: PhotoRepository,
    tagger: TaggerProvider,
    runner: JobRunner,
    finder: FaceProvider | None = None,
) -> bool:
    """Called at launch and whenever a drive is connected: finishes work that was interrupted,
    and reads photos again that an older version of the app read incompletely."""
    if runner.is_running():
        return False
    due = any(s.connected and s.unfinished for s in SourceRepository(repo._conn).all())
    if due or repo.outdated_count():
        _submit_sync(settings, tagger, runner, JobKind.SYNC, finder)
        return True
    if finder is not None and people_svc.is_waiting(settings, repo):
        return people_svc.find_people(settings, finder, runner)
    return False


def pause_indexing(runner: JobRunner) -> None:
    runner.pause()


def resume_indexing(runner: JobRunner) -> None:
    runner.resume()


def sync_now(
    settings: Settings,
    repo: PhotoRepository,
    tagger: TaggerProvider,
    runner: JobRunner,
    finder: FaceProvider | None = None,
) -> None:
    _submit_sync(settings, tagger, runner, JobKind.SYNC, finder)


def _submit_sync(
    settings: Settings,
    tagger: TaggerProvider,
    runner: JobRunner,
    kind: JobKind,
    finder: FaceProvider | None,
) -> None:
    """Scans every connected folder, and then looks for people in what is new if the user
    wants that."""
    if runner.is_running():
        return

    def _sync_job(progress: JobProgress, pause_event: threading.Event) -> None:
        conn = get_write_connection(settings.db_path)
        try:
            repo, sources = PhotoRepository(conn), SourceRepository(conn)
            for source in sources.all():
                if not source.connected:
                    continue
                sources.set_unfinished(source.id, True)
                _move_in(source, conn, repo, settings, progress)
                progress.kind, progress.total = kind, None
                run_sync(
                    source.path, repo, tagger, settings, progress, pause_event, TagRepository(conn), source
                )
                sources.set_unfinished(source.id, False)
        finally:
            conn.close()
        if finder is not None and settings.find_people:
            people_svc.people_job(settings, finder)(progress, pause_event)
        sources_svc.back_up(settings)

    runner.submit(_sync_job, kind)


def _move_in(
    source: Source,
    conn: sqlite3.Connection,
    repo: PhotoRepository,
    settings: Settings,
    progress: JobProgress,
) -> None:
    """Older versions kept a library inside each photo folder. Its tags, albums, people and
    prints join the central one before the folder is scanned."""
    index = sources_svc.has_old_library(source, conn)
    if index is None:
        return
    progress.kind, progress.done, progress.total = JobKind.IMPORT, 0, None
    progress.current_file = source.label
    try:
        import_legacy(conn, index, source.id, settings.app_data_dir)
    except sqlite3.Error as exc:
        repo.set_app_state(f"imported:{source.id}", "unreadable")
        raise RuntimeError(
            f"the old library in {source.label} couldn't be read, so its tags and albums were not moved. "
            "It is still there. Sync again to scan the photos afresh."
        ) from exc
    repo.set_app_state(f"imported:{source.id}", "1")
    # People from both libraries are sorted together once.
    repo.set_app_state(FACES_SORTED_KEY, "0,0")
    repo.set_app_state(FACES_STALE_KEY, "1")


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
