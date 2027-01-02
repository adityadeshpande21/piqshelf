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
    """Brings the index in line with the disk: new, edited, moved, copied and missing files.

    The first scan is the same thing with an empty index. Files already done are skipped in
    well under a millisecond, so an interrupted run simply starts again. SCAN_CURSOR_KEY is
    set only while a run is unfinished.
    """
    all_files = list(scan_tree(root))
    progress.total = len(all_files)
    repo.set_app_state(SCAN_CURSOR_KEY, "running")

    start_time = time.monotonic()
    for i, file_path in enumerate(all_files):
        pause_event.wait()
        progress.current_file = file_path.name
        try:
            process_file(file_path, repo, tagger, settings, repo._conn, tag_repo)
        except Exception:
            if not root.is_dir():
                raise FileNotFoundError(f"{root} was disconnected") from None
            progress.error_count += 1
        progress.done = i + 1

        elapsed = time.monotonic() - start_time
        progress.eta_seconds = elapsed / progress.done * (progress.total - progress.done)

    if not root.is_dir():
        raise FileNotFoundError(f"{root} was disconnected")  # don't call everything missing

    on_disk = {str(p) for p in all_files}
    for path in repo.all_copy_paths():
        if path not in on_disk:
            repo.remove_copy(path)
    for path in repo.all_indexed_paths():
        if path in on_disk:
            continue
        photo = repo.by_path(Path(path))
        if photo is None:
            continue
        copies = repo.copies_of(photo.id)
        if copies:
            repo.update_path(photo.id, copies[0])
        else:
            repo.set_status(photo.id, PhotoStatus.MISSING)

    repo.set_app_state(SCAN_CURSOR_KEY, "")
