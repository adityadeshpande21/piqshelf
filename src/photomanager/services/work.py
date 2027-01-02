"""Everything that takes a while: scanning folders, finding people, and looking at what photos
show. Each is a job in one queue, and each can be paused, stopped and picked up again."""

from __future__ import annotations

import sqlite3
import threading
from contextlib import closing
from pathlib import Path

from photomanager.ai.protocols import FaceProvider, PictureProvider
from photomanager.config.constants import FACES_SORTED_KEY, FACES_STALE_KEY
from photomanager.config.settings import Settings
from photomanager.data.connection import get_read_connection, get_write_connection
from photomanager.data.event_repository import EventRepository
from photomanager.data.legacy_import import import_legacy
from photomanager.data.photo_repository import PhotoRepository
from photomanager.data.scan_repository import ScanRepository
from photomanager.data.source_repository import SourceRepository
from photomanager.domain.entities import Source
from photomanager.domain.enums import JobKind, ScanMode
from photomanager.domain.jobs import JobProgress, JobStopped
from photomanager.indexing.events import find_events
from photomanager.indexing.sync import ScanResult, run_sync
from photomanager.services import people as people_svc
from photomanager.services import sources as sources_svc
from photomanager.services import tags as tags_svc
from photomanager.system.job_runner import JobRunner

PEOPLE, LOOK = "people", "look"
_EVENTS = "events_found"


class Work:
    def __init__(
        self, settings: Settings, runner: JobRunner, finder: FaceProvider, model: PictureProvider
    ) -> None:
        self.settings, self.runner, self.finder, self.model = settings, runner, finder, model

    # ---- scanning ----

    def scan(self, source_id: int, rel: str = "", mode: ScanMode = ScanMode.NEW) -> bool:
        """Scans a folder, or a folder inside it (`rel` ends with a slash). False if the same
        scan is already waiting."""
        with closing(get_read_connection(self.settings.db_path)) as conn:
            source = SourceRepository(conn).get(source_id)
        if source is None:
            return False
        label = rel.rstrip("/").rsplit("/", 1)[-1] or source.label

        def job(progress: JobProgress, control: threading.Event) -> None:
            self._scan(source_id, rel, mode, progress, control)

        return self.runner.submit(job, JobKind.SCAN, label, key=f"scan:{source_id}:{rel}:{mode.value}")

    def check(self, everything: bool = False) -> int:
        """Looks for what is new, at launch and when a drive is connected: folders that are
        checked by themselves, and folders whose last scan was cut short. Also carries on with
        people and tags. Returns how many folders will be scanned."""
        with closing(get_read_connection(self.settings.db_path)) as conn:
            due = [
                s for s in SourceRepository(conn).all()
                if s.connected and (everything or s.auto_check or s.unfinished)
            ]
        for source in due:
            self.scan(source.id)
        if not due:
            self.carry_on()
        return len(due)

    def _scan(
        self, source_id: int, rel: str, mode: ScanMode, progress: JobProgress, control: threading.Event
    ) -> None:
        with closing(get_write_connection(self.settings.db_path)) as conn:
            repo, sources, scans = PhotoRepository(conn), SourceRepository(conn), ScanRepository(conn)
            source = sources.get(source_id)
            if source is None or not source.connected:
                return
            if not rel:
                sources.set_unfinished(source.id, True)
                _move_in(source, conn, repo, self.settings, progress)
                progress.kind = JobKind.SCAN
            root = source.path / rel
            while not root.is_dir() and root != source.path:
                root = root.parent  # the folder itself was moved or deleted
            if mode is ScanMode.ALL:
                repo.read_again(source.id, root)
            run, result, state = scans.start(source.id, rel), ScanResult(), "failed"
            try:
                run_sync(root, repo, self.settings, progress, control, source, result)
                state = "done"
            except JobStopped:
                state = "stopped"
                raise
            finally:
                scans.finish(run, state, result.added, result.changed, result.missing, result.failed)
            if not rel:
                sources.set_unfinished(source.id, False)
        sources_svc.back_up(self.settings)
        if result.added or result.changed or result.missing or not self._have_events():
            self.find_events()
        self.carry_on()

    # ---- events ----

    def _have_events(self) -> bool:
        with closing(get_read_connection(self.settings.db_path)) as conn:
            return bool(PhotoRepository(conn).get_app_state(_EVENTS))

    def find_events(self) -> None:
        def job(progress: JobProgress, control: threading.Event) -> None:
            with closing(get_write_connection(self.settings.db_path)) as conn:
                find_events(EventRepository(conn))
                PhotoRepository(conn).set_app_state(_EVENTS, "1")

        self.runner.submit(job, JobKind.EVENTS, key="events")

    # ---- people, tags and search by description ----

    def carry_on(self) -> None:
        """Finds people in photos nobody has looked at yet, and then what those photos show."""
        with closing(get_read_connection(self.settings.db_path)) as conn:
            people = people_svc.is_waiting(self.settings, PhotoRepository(conn))
            things = tags_svc.is_waiting(self.settings, conn)
        if people:
            self.runner.submit(
                people_svc.people_job(self.settings, self.finder), JobKind.FACES, key=PEOPLE, background=True
            )
        if things:
            self.runner.submit(
                tags_svc.look_job(self.settings, self.model), JobKind.LOOK, key=LOOK, background=True
            )

    def find_people(self) -> None:
        """The user wants people found, now and in every later scan."""
        self.settings.find_people = True
        self.settings.save()
        self.carry_on()

    def find_things(self) -> None:
        """The user wants tags and search by description, now and for every later photo."""
        self.settings.find_things = True
        self.settings.save()
        self.carry_on()

    def again(self, source_id: int, rel: str, people: bool = False, tags: bool = False) -> None:
        """Finds people or tags afresh in one folder. Names and corrections stay."""
        with closing(get_write_connection(self.settings.db_path)) as conn:
            source = SourceRepository(conn).get(source_id)
            if source is None:
                return
            PhotoRepository(conn).look_again(source_id, source.path / rel, people, tags)
        self.carry_on()

    def tags_changed(self) -> None:
        """Tags were added, switched off or made stricter: every photo is compared again."""
        with closing(get_write_connection(self.settings.db_path)) as conn:
            tags_svc.bump_version(conn)
        if self.runner.has(LOOK):
            self.runner.stop(LOOK)
        self.carry_on()


def _move_in(
    source: Source,
    conn: sqlite3.Connection,
    repo: PhotoRepository,
    settings: Settings,
    progress: JobProgress,
) -> None:
    """Older versions kept a library inside each photo folder. Its tags, albums, people and
    prints join the central one before the folder is scanned."""
    index: Path | None = sources_svc.has_old_library(source, conn)
    if index is None:
        return
    progress.kind = JobKind.IMPORT
    try:
        import_legacy(conn, index, source.id, settings.app_data_dir)
    except sqlite3.Error as exc:
        repo.set_app_state(f"imported:{source.id}", "unreadable")
        raise RuntimeError(
            f"the old library in {source.label} couldn't be read, so its tags and albums were not moved. "
            "It is still there. Scan again to read the photos afresh."
        ) from exc
    repo.set_app_state(f"imported:{source.id}", "1")
    # People from both libraries are sorted together once.
    repo.set_app_state(FACES_SORTED_KEY, "0,0")
    repo.set_app_state(FACES_STALE_KEY, "1")
