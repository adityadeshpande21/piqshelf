from __future__ import annotations

import threading
import time
from pathlib import Path

from photomanager.ai.protocols import TaggerProvider
from photomanager.config.constants import SCAN_CURSOR_KEY
from photomanager.config.settings import Settings
from photomanager.data.photo_repository import PhotoRepository
from photomanager.data.tag_repository import TagRepository
from photomanager.domain.enums import PhotoStatus
from photomanager.domain.jobs import JobProgress
from photomanager.indexing.pipeline import process_file
from photomanager.indexing.scanner import scan_tree


def run_sync(
    root: Path,
    repo: PhotoRepository,
    tagger: TaggerProvider,
    settings: Settings,
    progress: JobProgress,
    pause_event: threading.Event,
    tag_repo: TagRepository | None = None,
) -> None:
    """Incremental sync: detect new, changed, moved, and missing files."""
    # Snapshot of what the index currently knows
    index_snapshot = repo.all_indexed_paths()  # {path_str: (mtime, filesize)}

    # Walk disk
    disk_paths: set[str] = set()
    all_files = list(scan_tree(root))
    progress.total = len(all_files)

    start_time = time.monotonic()
    accounted_hashes: set[str] = set()  # hashes we've seen on disk this sync

    for i, file_path in enumerate(all_files):
        pause_event.wait()

        path_str = str(file_path)
        disk_paths.add(path_str)
        progress.current_file = file_path.name

        try:
            st = file_path.stat()
            mtime = int(st.st_mtime_ns // 1_000_000_000)
            filesize = st.st_size

            if path_str in index_snapshot:
                idx_mtime, idx_size = index_snapshot[path_str]
                if mtime == idx_mtime and filesize == idx_size:
                    existing = repo.by_path(file_path)
                    if existing:
                        accounted_hashes.add(existing.content_hash)
                        thumb_ok = existing.thumb_path and Path(existing.thumb_path).exists()
                        if thumb_ok:
                            # Unchanged — hash tracked so move detection works
                            progress.done = i + 1
                            continue
                        # Thumb missing (e.g. thumbs dir cleared): fall through to
                        # process_file, whose fast path regenerates it.

            # New or changed: run through pipeline (handles move detection internally)
            photo = process_file(file_path, repo, tagger, settings, repo._conn, tag_repo)
            accounted_hashes.add(photo.content_hash)
        except Exception:
            progress.error_count += 1

        progress.done = i + 1
        repo.set_app_state(SCAN_CURSOR_KEY, path_str)

        elapsed = time.monotonic() - start_time
        if progress.done > 0 and progress.total:
            progress.eta_seconds = elapsed / progress.done * (progress.total - progress.done)

    # Mark files no longer on disk as MISSING (only if their hash wasn't seen elsewhere = not a move)
    for path_str, _ in index_snapshot.items():
        if path_str not in disk_paths:
            existing = repo.by_path(Path(path_str))
            if existing and existing.content_hash not in accounted_hashes:
                repo.set_status(existing.id, PhotoStatus.MISSING)
