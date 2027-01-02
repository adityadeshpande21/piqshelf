from __future__ import annotations

import os
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from photomanager.ai.face_provider import SIDE
from photomanager.ai.protocols import FaceProvider
from photomanager.config.constants import FACES_SORTED_KEY
from photomanager.data.people_repository import PeopleRepository
from photomanager.data.photo_repository import PhotoRepository
from photomanager.domain.faces import FoundFace
from photomanager.domain.jobs import JobProgress
from photomanager.indexing.face_grouping import group_faces
from photomanager.system.images import open_upright

_BATCH = 64
_LARGE, _FEW = 50_000, 0.05  # when placing only the new faces is worth it


def run_face_pass(
    folders: list[Path],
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
            if failed and (gone := next((f for f in folders if not f.is_dir()), None)):
                raise FileNotFoundError(f"{gone} was disconnected")
            progress.error_count += failed
            # A photo that can't be read counts as looked at; it is tried again if it changes.
            people.record([(photo_id, faces or []) for photo_id, faces in results])
            progress.done += len(batch)
            elapsed = time.monotonic() - start_time
            progress.eta_seconds = elapsed / progress.done * max(0, (progress.total or 0) - progress.done)


def run_grouping(people: PeopleRepository, state: PhotoRepository, progress: JobProgress) -> None:
    """Sorts faces into people. Named and hidden people keep every face they have.

    Normally all groups without a name are rebuilt. In a large library that takes a while, so
    a few new photos are only placed with the people and groups that exist; once enough of
    them have come in, everything is sorted again.
    """
    progress.eta_seconds = None
    progress.current_file = "grouping"
    placed, sorted_to = (int(n) for n in (state.get_app_state(FACES_SORTED_KEY) or "0,0").split(","))
    new, total = people.faces_since(sorted_to)
    quick = bool(sorted_to) and total > _LARGE and new < total * _FEW
    newest = people.newest_face()
    faces = people.load_groupable(keep_groups=quick)

    def tick(done: int, of: int) -> None:
        progress.done, progress.total = done, of

    grouping = group_faces(
        faces.face_ids, faces.photo_ids, faces.person_ids, faces.turns, faces.vectors,
        people.refused(), only=faces.face_ids > placed if quick else None, tick=tick,
    )
    people.apply_grouping(grouping, keep_groups=quick)
    state.set_app_state(FACES_SORTED_KEY, f"{newest},{sorted_to if quick else newest}")
