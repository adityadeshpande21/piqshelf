from __future__ import annotations

import os
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from photomanager.ai.face_provider import SIDE
from photomanager.ai.protocols import FaceProvider
from photomanager.data.people_repository import PeopleRepository
from photomanager.domain.faces import FoundFace
from photomanager.domain.jobs import JobProgress
from photomanager.indexing.face_grouping import group_faces
from photomanager.system.images import open_upright

_BATCH = 64


def run_face_pass(
    root: Path,
    people: PeopleRepository,
    finder: FaceProvider,
    progress: JobProgress,
    pause_event: threading.Event,
    workers: int | None = None,
) -> None:
    """Looks for faces in every photo that hasn't been looked at. Each batch is saved as it
    finishes, so an interrupted run carries on where it stopped."""
    progress.total, progress.done = people.unseen_count(), 0
    progress.eta_seconds = None
    start_time = time.monotonic()

    def look(job: tuple[int, str]) -> tuple[int, list[FoundFace] | None]:
        photo_id, path = job
        try:
            return photo_id, finder.find(open_upright(Path(path), at_least=SIDE))
        except Exception:
            return photo_id, None

    # Leave two cores for the window and the rest of the Mac.
    with ThreadPoolExecutor(workers or max(1, min(8, (os.cpu_count() or 2) - 2))) as pool:
        last = 0
        while batch := people.unseen(after=last, limit=_BATCH):
            pause_event.wait()
            last = batch[-1][0]
            progress.current_file = Path(batch[0][1]).name
            results = list(pool.map(look, batch))
            failed = sum(faces is None for _, faces in results)
            if failed and not root.is_dir():
                raise FileNotFoundError(f"{root} was disconnected")
            progress.error_count += failed
            # A photo that can't be read counts as looked at; it is tried again if it changes.
            people.record([(photo_id, faces or []) for photo_id, faces in results])
            progress.done += len(batch)
            elapsed = time.monotonic() - start_time
            progress.eta_seconds = elapsed / progress.done * max(0, (progress.total or 0) - progress.done)


def run_grouping(people: PeopleRepository, progress: JobProgress) -> None:
    """Sorts all faces into people. Named and hidden people keep every face they have; only
    the groups nobody has named are rebuilt."""
    progress.eta_seconds = None
    progress.current_file = "grouping"
    faces = people.load_groupable()

    def tick(done: int, total: int) -> None:
        progress.done, progress.total = done, total

    people.apply_grouping(
        group_faces(
            faces.face_ids, faces.photo_ids, faces.person_ids, faces.turns, faces.vectors,
            people.refused(), tick,
        )
    )
