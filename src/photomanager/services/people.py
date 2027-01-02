from __future__ import annotations

import threading
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from PIL import Image

from photomanager.ai.protocols import FaceProvider
from photomanager.config.constants import FACES_STALE_KEY
from photomanager.config.settings import Settings
from photomanager.data.connection import get_read_connection, get_write_connection
from photomanager.data.people_repository import PeopleRepository
from photomanager.data.photo_repository import PhotoRepository
from photomanager.data.share_repository import ShareRepository
from photomanager.data.source_repository import SourceRepository
from photomanager.domain.entities import Photo
from photomanager.domain.enums import JobKind
from photomanager.domain.faces import Face, Person
from photomanager.domain.jobs import JobProgress
from photomanager.indexing.face_grouping import asking_limit, closeness
from photomanager.indexing.face_pipeline import run_face_pass, run_grouping
from photomanager.search.filters import Page
from photomanager.system.images import open_upright
from photomanager.system.job_runner import JobRunner

Job = Callable[[JobProgress, threading.Event], None]
_PICTURE = 200


@dataclass
class Suggestions:
    """What might also be this person, closest first."""

    faces: list[int]
    groups: list[Person]


@dataclass
class PeoplePage:
    """Everything the People page shows."""

    named: list[Person]
    groups: list[Person]
    hidden: list[Person]
    waiting: int  # unnamed groups in all
    new: dict[int, int]  # photos each person hasn't been sent yet
    faces: dict[int, list[int]]  # a few faces of each unnamed group
    pictures: dict[int, Path]


# ---- finding ----


def people_job(settings: Settings, finder: FaceProvider) -> Job:
    """Finds faces in photos that are new or changed, then sorts them into people."""

    def _job(progress: JobProgress, pause_event: threading.Event) -> None:
        progress.kind = JobKind.FACES
        progress.done, progress.total, progress.eta_seconds = 0, None, None
        if not finder.is_ready():
            progress.current_file = "download"

            def _downloaded(done: int, total: int) -> None:
                progress.done, progress.total = done, total

            finder.fetch(_downloaded)
        conn = get_write_connection(settings.db_path)
        try:
            people, state = PeopleRepository(conn), PhotoRepository(conn)
            if people.unseen_count():
                state.set_app_state(FACES_STALE_KEY, "1")  # so a run cut short still gets grouped
                folders = [s.path for s in SourceRepository(conn).all() if s.connected]
                run_face_pass(folders, people, finder, progress, pause_event)
            if state.get_app_state(FACES_STALE_KEY):
                progress.kind = JobKind.GROUP
                run_grouping(people, state, progress)
                state.set_app_state(FACES_STALE_KEY, "")
        finally:
            conn.close()

    return _job


def find_people(settings: Settings, finder: FaceProvider, runner: JobRunner) -> bool:
    """Starts looking for people, and keeps doing so after every later sync."""
    if not settings.find_people:
        settings.find_people = True
        settings.save()
    if runner.is_running():
        return False
    runner.submit(people_job(settings, finder), JobKind.FACES)
    return True


def is_waiting(settings: Settings, repo: PhotoRepository) -> bool:
    """Photos nobody has looked at yet, or faces not sorted yet."""
    return settings.find_people and bool(
        repo.get_app_state(FACES_STALE_KEY) or PeopleRepository(repo._conn).unseen_count()
    )


# ---- naming and correcting ----


def name_group(face_ids: list[int], name: str, people: PeopleRepository) -> int | None:
    """Names the group these faces are in now (groups may have been rebuilt since the page
    was drawn). Using a name that exists joins the two."""
    name = " ".join(name.split())
    person_id = next(
        (f.person_id for f in map(people.face, face_ids) if f is not None and f.person_id), None
    )
    if not name or person_id is None:
        return None
    return rename(person_id, name, people)


def rename(person_id: int, name: str, people: PeopleRepository) -> int:
    name = " ".join(name.split())
    other = people.find_by_name(name)
    if other is not None and other != person_id:
        people.merge(person_id, into=other)
        return other
    people.rename(person_id, name)
    return person_id


def name_face(face_id: int, name: str, people: PeopleRepository) -> int | None:
    """Says who one face is, without touching the rest of its group."""
    name = " ".join(name.split())
    if not name:
        return None
    person_id = people.find_by_name(name) or people.create(name)
    people.assign(face_id, person_id)
    return person_id


def not_this_person(photo_ids: list[int], person_id: int, people: PeopleRepository) -> int:
    faces = [f for f in (people.face_of(person_id, p) for p in photo_ids) if f is not None]
    for face_id in faces:
        people.refuse(face_id, person_id)
    return len(faces)


def refuse_group(group_id: int, person_id: int, people: PeopleRepository) -> None:
    for face_id in people.sample_faces(group_id, limit=100_000):
        people.refuse(face_id, person_id)


def suggestions(person_id: int, people: PeopleRepository, limit: int = 24) -> Suggestions:
    mine = people.vectors_of(person_id)
    table = people.candidates(person_id)
    if not len(mine) or not len(table.face_ids):
        return Suggestions([], [])
    score, floor = closeness(table.vectors, mine), asking_limit(mine)

    groups: dict[int, list[float]] = {}
    faces: list[int] = []
    for i in np.argsort(-score):
        group = int(table.person_ids[i])
        if group:
            groups.setdefault(group, []).append(float(score[i]))
        elif score[i] >= floor and len(faces) < limit:
            faces.append(int(table.face_ids[i]))
    ranked = sorted(((float(np.median(s)), g) for g, s in groups.items()), reverse=True)
    close = [people.get(g) for s, g in ranked[:6] if s >= floor]
    return Suggestions(faces, [p for p in close if p is not None])


# ---- reading ----


def people_page(settings: Settings, groups: int, with_hidden: bool) -> PeoplePage:
    """Safe to call from a worker thread: it uses its own connection."""
    conn = get_read_connection(settings.db_path)
    try:
        people = PeopleRepository(conn)
        page = PeoplePage(
            named=people.named(),
            groups=people.unnamed(groups),
            hidden=people.hidden() if with_hidden else [],
            waiting=people.unnamed_count(),
            new=ShareRepository(conn).new_counts(),
            faces={},
            pictures={},
        )
        page.faces = {g.id: people.sample_faces(g.id) for g in page.groups}
    finally:
        conn.close()
    covers = [p.cover_face_id for p in (*page.named, *page.hidden) if p.cover_face_id]
    samples = [face for faces in page.faces.values() for face in faces]
    page.pictures = face_pictures([*samples, *covers], settings)
    return page


def person_photos(person_id: int, page: Page, people: PeopleRepository) -> tuple[list[Photo], int]:
    return people.photos_of(person_id, page), people.count_here(person_id)


def face_pictures(face_ids: list[int], settings: Settings) -> dict[int, Path]:
    """A small square picture of each face, made the first time it is needed."""
    conn = get_read_connection(settings.db_path)
    try:
        people, photos = PeopleRepository(conn), PhotoRepository(conn)
        jobs: list[tuple[Face, Photo]] = []
        for face_id in dict.fromkeys(face_ids):
            face = people.face(face_id)
            photo = photos.get(face.photo_id) if face else None
            if face and photo:
                jobs.append((face, photo))
    finally:
        conn.close()
    with ThreadPoolExecutor(6) as pool:
        made = list(pool.map(lambda job: _face_picture(job[0], job[1], settings.faces_dir), jobs))
        return {face.id: path for (face, _), path in zip(jobs, made, strict=True) if path}


def _face_picture(face: Face, photo: Photo, folder: Path) -> Path | None:
    target = folder / f"{face.id % 100:02d}" / f"{face.id}.jpg"
    if target.is_file():
        return target
    try:
        # The thumbnail is enough for a large face; small ones are cut from the original.
        longest = max(photo.width or 0, photo.height or 0) or 1
        on_thumb = face.w * (photo.width or longest) / longest * 512
        if on_thumb >= 110 and photo.thumb_path:
            with Image.open(photo.thumb_path) as thumb:
                image = thumb.convert("RGB")
        else:
            image = open_upright(photo.path, at_least=1024)
        w, h = image.size
        half = max(face.w * w, face.h * h) * 0.72
        cx, cy = (face.x + face.w / 2) * w, (face.y + face.h / 2) * h
        box = (round(cx - half), round(cy - half), round(cx + half), round(cy + half))
        picture = image.crop(box).resize((_PICTURE, _PICTURE), Image.Resampling.LANCZOS)
        target.parent.mkdir(parents=True, exist_ok=True)
        part = target.with_suffix(".part")
        picture.save(part, "JPEG", quality=85)
        part.replace(target)
        return target
    except Exception:
        return None
