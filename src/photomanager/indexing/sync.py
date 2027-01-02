from __future__ import annotations

import threading
import time
from dataclasses import dataclass
from pathlib import Path

from PIL import UnidentifiedImageError

from photomanager.config.settings import Settings
from photomanager.data.folder_repository import FolderRepository
from photomanager.data.photo_repository import PhotoRepository
from photomanager.data.scan_repository import ScanRepository
from photomanager.domain.entities import Source
from photomanager.domain.enums import PhotoStatus
from photomanager.domain.jobs import JobProgress
from photomanager.indexing.pipeline import process_file
from photomanager.indexing.scanner import scan_files
from photomanager.system.raw import is_raw

_FILE_EVERY = 5.0  # seconds between giving new photos their folder


@dataclass
class ScanResult:
    added: int = 0
    changed: int = 0
    missing: int = 0
    failed: int = 0


def run_sync(
    root: Path,
    repo: PhotoRepository,
    settings: Settings,
    progress: JobProgress,
    pause_event: threading.Event,
    source: Source | None = None,
    result: ScanResult | None = None,
) -> ScanResult:
    """Brings the library in line with one folder, or with a folder inside it: new, edited,
    moved, copied and missing files.

    Files that haven't changed are never opened, so checking a large folder is a matter of
    listing it. An interrupted run simply starts again.
    """
    result = result if result is not None else ScanResult()
    source_id = source.id if source else None
    folders, scans = FolderRepository(repo._conn), ScanRepository(repo._conn)
    known = repo.known_files(source_id, root)
    unreadable = scans.problem_paths(source_id)
    progress.total, progress.done = None, 0

    on_disk: set[str] = set()
    todo: list[str] = []
    for n, (path, mtime, size) in enumerate(scan_files(root)):
        if n % 500 == 0:
            pause_event.wait()
            progress.done = n
        on_disk.add(path)
        before = known.get(path)
        if before is None or before[:2] != (mtime, size) or not before[2]:
            todo.append(path)
    if not root.is_dir():
        raise FileNotFoundError(f"{root} was disconnected")

    todo.sort(key=is_raw)  # the JPEG of a shot first, so that its RAW file finds it
    progress.total, progress.done = len(todo), 0
    start_time = last_filed = time.monotonic()
    newest = repo.newest_id()
    for i, path in enumerate(todo):
        pause_event.wait()
        file_path = Path(path)
        progress.current_file = file_path.name
        try:
            photo = process_file(file_path, repo, settings, source)
            if photo.id > newest:
                result.added += 1
                newest = photo.id
            elif path in known and known[path][2]:
                result.changed += 1
            if path in unreadable:
                scans.solved([path])
        except Exception as exc:
            if not root.is_dir():
                raise FileNotFoundError(f"{root} was disconnected") from None
            result.failed += 1
            progress.error_count += 1
            scans.report(file_path, source_id, _reason(exc, file_path))
        progress.done = i + 1
        now = time.monotonic()
        progress.eta_seconds = (now - start_time) / progress.done * (progress.total - progress.done)
        if now - last_filed > _FILE_EVERY:
            folders.file_photos()
            last_filed = now

    if not root.is_dir():
        raise FileNotFoundError(f"{root} was disconnected")  # don't call everything missing
    scans.solved([p for p in unreadable if p not in on_disk and not Path(p).exists()])
    inside = f"{str(root).rstrip('/')}/"
    for path in repo.copy_paths(source_id):
        if path.startswith(inside) and path not in on_disk:
            repo.remove_copy(path)
    for path in known:
        if path in on_disk:
            continue
        photo_gone = repo.by_path(Path(path))
        if photo_gone is None or photo_gone.status != PhotoStatus.INDEXED:
            continue
        copies = repo.copies_of(photo_gone.id)
        if copies:
            repo.update_path(photo_gone.id, copies[0][0], source_id=copies[0][1])
        else:
            repo.set_status(photo_gone.id, PhotoStatus.MISSING)
            result.missing += 1
    folders.file_photos()
    return result


def _reason(exc: Exception, path: Path) -> str:
    try:
        if path.stat().st_size == 0:
            return "The file is empty"
    except OSError:
        return "The file can't be opened"
    if is_raw(path) and not isinstance(exc, PermissionError):
        return "This RAW file is damaged, or from a camera PiqShelf doesn't know yet"
    if isinstance(exc, UnidentifiedImageError):
        return "This isn't a picture, or it is damaged"
    if isinstance(exc, PermissionError):
        return "PiqShelf isn't allowed to read it"
    return "The picture is damaged"
