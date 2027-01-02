"""The photo folders in the library: adding, removing, and noticing drives that come and go."""

from __future__ import annotations

import os
import sqlite3
import time
from contextlib import closing
from pathlib import Path

from photomanager.config.constants import SCHEMA_VERSION
from photomanager.config.settings import Settings
from photomanager.data.connection import get_read_connection, get_write_connection
from photomanager.data.folder_repository import FolderRepository
from photomanager.data.legacy_import import legacy_index
from photomanager.data.photo_repository import PhotoRepository
from photomanager.data.scan_repository import ScanRepository
from photomanager.data.schema import ensure_schema, stored_version
from photomanager.data.source_repository import SourceRepository
from photomanager.domain.entities import ScanProblem, ScanRun, Source
from photomanager.services.tags import fill_catalog
from photomanager.system.source_monitor import SourceMonitor, volume_of

_BACKUPS, _DAY = 2, 24 * 3600


def open_library(settings: Settings) -> None:
    """Creates or updates the central library. A folder chosen in an older version, which kept
    its library beside the photos, is added here and moved in by the next scan."""
    settings.app_data_dir.mkdir(parents=True, exist_ok=True)
    settings.prints_dir.mkdir(parents=True, exist_ok=True)
    with closing(get_write_connection(settings.db_path)) as conn:
        if 0 < stored_version(conn) < SCHEMA_VERSION:
            _keep_copy(conn, settings, f"before-version-{SCHEMA_VERSION}.db")
        ensure_schema(conn)
        fill_catalog(conn)
        FolderRepository(conn).file_photos()
        sources = SourceRepository(conn)
        if settings.legacy_source is not None and not sources.all():
            folder = settings.legacy_source
            sources.add(folder, folder.name or str(folder), connected=False)
    if settings.legacy_source is not None:
        settings.legacy_source = None
        settings.save()


def add_folder(path: Path, settings: Settings) -> Source:
    path = path.expanduser().resolve()
    if not path.is_dir():
        raise ValueError(f"{path} can't be found. Is the drive connected?")
    if not os.access(path, os.R_OK):
        raise PermissionError(f"PiqShelf isn't allowed to read {path}.")
    with closing(get_write_connection(settings.db_path)) as conn:
        sources = SourceRepository(conn)
        for other in sources.all():
            if other.path == path:
                return other
            if other.path in path.parents:
                raise ValueError(f"{path.name} is already part of {other.label}.")
            if path in other.path.parents:
                raise ValueError(f"{path.name} contains {other.label}, which is already in your library.")
        volume = volume_of(path)
        label = path.name or (volume.name if volume else str(path))
        if volume is not None and volume.mount != Path("/") and volume.mount != path:
            label = f"{path.name} on {volume.name}"
        return sources.add(
            path,
            label,
            volume.id if volume else None,
            os.path.relpath(path, volume.mount) if volume else None,
            thumbs_on_mac=not _can_write(path),
        )


def _can_write(folder: Path) -> bool:
    try:
        (folder / ".piqshelf" / "thumbs").mkdir(parents=True, exist_ok=True)
        return os.access(folder / ".piqshelf" / "thumbs", os.W_OK)
    except OSError:
        return False


def list_folders(settings: Settings) -> list[tuple[Source, int]]:
    """Every folder with the number of photos in it."""
    with closing(get_read_connection(settings.db_path)) as conn:
        sources = SourceRepository(conn)
        counts = sources.photo_counts()
        return [(s, counts.get(s.id, 0)) for s in sources.all()]


def scan_state(source: Source, rel: str, settings: Settings) -> tuple[ScanRun | None, int]:
    """(the last scan of this folder, files in it that couldn't be read)"""
    with closing(get_read_connection(settings.db_path)) as conn:
        scans = ScanRepository(conn)
        return scans.last(source.id, rel), scans.problem_count(source.id, _inside(source, rel))


def problems(source: Source, rel: str, settings: Settings) -> list[ScanProblem]:
    with closing(get_read_connection(settings.db_path)) as conn:
        return ScanRepository(conn).problems(source.id, _inside(source, rel))


def _inside(source: Source, rel: str) -> str:
    return f"{str(source.path).rstrip('/')}/{rel}"


def recent_scans(settings: Settings, limit: int = 12) -> list[ScanRun]:
    with closing(get_read_connection(settings.db_path)) as conn:
        return ScanRepository(conn).recent(limit)


def locate_photo(photo_id: int, settings: Settings) -> tuple[Source, str] | None:
    """The source and folder a photo is in."""
    with closing(get_read_connection(settings.db_path)) as conn:
        photo = PhotoRepository(conn).get(photo_id)
        source = SourceRepository(conn).get(photo.source_id) if photo and photo.source_id else None
    if photo is None or source is None:
        return None
    try:
        rel = photo.path.parent.relative_to(source.path).as_posix()
    except ValueError:
        return source, ""
    return source, "" if rel == "." else f"{rel}/"


def rename_folder(source_id: int, label: str, settings: Settings) -> None:
    """Only the name shown in the app."""
    label = " ".join(label.split())
    if label:
        with closing(get_write_connection(settings.db_path)) as conn:
            SourceRepository(conn).rename(source_id, label)


def set_auto_check(source_id: int, on: bool, settings: Settings) -> None:
    with closing(get_write_connection(settings.db_path)) as conn:
        SourceRepository(conn).set_auto_check(source_id, on)


def remove_folder(source_id: int, settings: Settings) -> None:
    with closing(get_write_connection(settings.db_path)) as conn:
        SourceRepository(conn).remove(source_id)


def refresh(settings: Settings, monitor: SourceMonitor) -> bool:
    """Updates which folders are connected, and where. True if anything changed."""
    with closing(get_read_connection(settings.db_path)) as conn:
        found = [(s, monitor.locate(s)) for s in SourceRepository(conn).all()]
    monitor.done_searching()
    changed = [(s, p) for s, p in found if s.connected != (p is not None) or (p and p != s.path)]
    if not changed:
        return False
    with closing(get_write_connection(settings.db_path)) as conn:
        sources = SourceRepository(conn)
        for source, path in changed:
            if path is not None and path != source.path:
                sources.relocate(source, path)
            if path is not None and not source.volume_id and (volume := volume_of(path)):
                sources.set_volume(source.id, volume.id, os.path.relpath(path, volume.mount))
            sources.set_connected(source.id, path is not None)
        sources.use_connected_copies()
    return True


def has_old_library(source: Source, conn: sqlite3.Connection) -> Path | None:
    """The library an older version kept in this folder, if it hasn't been moved in yet."""
    index = legacy_index(source.path)
    if index is None:
        return None
    done = conn.execute("SELECT 1 FROM app_state WHERE key = ?", (f"imported:{source.id}",)).fetchone()
    return None if done else index


def back_up(settings: Settings) -> Path | None:
    """One copy a day of the library, because names can't be worked out again. Keeps two."""
    folder = settings.app_data_dir / "Backups"
    folder.mkdir(parents=True, exist_ok=True)
    existing = sorted(folder.glob("library-*.db"))
    if existing and time.time() - existing[-1].stat().st_mtime < _DAY:
        return None
    with closing(get_read_connection(settings.db_path)) as conn:
        target = _keep_copy(conn, settings, f"library-{time.strftime('%Y-%m-%d')}.db")
    for old in sorted(folder.glob("library-*.db"))[:-_BACKUPS]:
        old.unlink(missing_ok=True)
    return target


def _keep_copy(conn: sqlite3.Connection, settings: Settings, name: str) -> Path:
    folder = settings.app_data_dir / "Backups"
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / name
    part = target.with_suffix(".part")
    part.unlink(missing_ok=True)
    with closing(sqlite3.connect(part)) as out:
        conn.backup(out)
        out.execute("PRAGMA journal_mode = DELETE")  # one file, easy to copy back
    part.replace(target)
    return target
