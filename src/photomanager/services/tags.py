"""The tags PiqShelf adds by itself, the user's own, and the questions about the doubtful ones."""

from __future__ import annotations

import sqlite3
import threading
from collections.abc import Callable
from contextlib import closing
from dataclasses import dataclass, field

from photomanager.ai.protocols import PictureProvider
from photomanager.config.settings import Settings
from photomanager.data.connection import get_read_connection, get_write_connection
from photomanager.data.event_repository import EventRepository
from photomanager.data.people_repository import PeopleRepository
from photomanager.data.photo_repository import PhotoRepository
from photomanager.data.source_repository import SourceRepository
from photomanager.data.tag_repository import TagRepository
from photomanager.data.vector_repository import VectorRepository
from photomanager.domain.entities import Tag
from photomanager.domain.enums import JobKind
from photomanager.domain.jobs import JobProgress
from photomanager.domain.tag_catalog import CATALOG, FEWER, GROUPS, MORE, SURE
from photomanager.indexing.events import find_events
from photomanager.indexing.look_pipeline import run_look_pass, run_tag_pass

Job = Callable[[JobProgress, threading.Event], None]
_VERSION, _CATALOG = "tags_version", "tag_catalog"
OWN = "Your own"
_EXTRA: dict[str | None, float] = {"fewer": FEWER, "more": MORE}
_NOBODY = ("Dog", "Cat", "Zoo or safari", "Greetings and forwards")


@dataclass
class TagCard:
    tag: Tag
    photos: int
    cover: int | None
    maybe: int


@dataclass
class TagsPage:
    """Everything the Tags page shows: groups of tags that have photos."""

    groups: list[tuple[str, list[TagCard]]] = field(default_factory=list)
    off: int = 0  # tags that are switched off
    empty: int = 0  # tags that fit no photo so far


# ---- the list ----


def fill_catalog(conn: sqlite3.Connection) -> None:
    """Adds the tags of this version's list, and brings the others up to date. What the user
    switched off, or made stricter or looser, stays that way."""
    state, tags = PhotoRepository(conn), TagRepository(conn)
    known = set(filter(None, (state.get_app_state(_CATALOG) or "").split("|")))
    changed = False
    for c in CATALOG:
        tag = tags.find(c.name) if c.name in known else None
        if c.name in known and tag is None:
            continue  # the user deleted it
        cutoff = c.cut + _EXTRA.get(tag.level if tag else None, 0.0)
        if tag is not None and (tag.phrases, tag.cutoff) == (c.phrases, cutoff):
            continue
        tags.define(
            c.name, c.phrases, c.marathi, c.group, looked_for=tag.looked_for if tag else True, cutoff=cutoff
        )
        changed = True
    if changed:
        state.set_app_state(_CATALOG, "|".join(sorted(known | {c.name for c in CATALOG})))
        bump_version(conn)


def version(conn: sqlite3.Connection) -> int:
    return int(PhotoRepository(conn).get_app_state(_VERSION) or 1)


def bump_version(conn: sqlite3.Connection) -> None:
    PhotoRepository(conn).set_app_state(_VERSION, str(version(conn) + 1))


def add_own(name: str, looks_like: str, conn: sqlite3.Connection) -> Tag | None:
    """A tag of the user's. With a description PiqShelf looks for it too."""
    name = " ".join(name.split())
    if not name:
        return None
    phrases = [p for p in (" ".join(part.split()) for part in looks_like.split(",")) if p]
    tags = TagRepository(conn)
    before = tags.find(name)
    if not phrases:
        return before or tags.get_or_create(name)
    return tags.define(
        name, phrases, before.other_name if before else None, before.grouping if before else None, cutoff=_usual(name)
    )


def _usual(name: str) -> float:
    return next((c.cut for c in CATALOG if c.name == name), SURE)


def set_level(tag_id: int, level: str, conn: sqlite3.Connection) -> None:
    """"fewer": only photos that surely fit. "more": also photos that probably do."""
    tags = TagRepository(conn)
    tag = tags.get(tag_id)
    if tag is not None:
        kept = level if level in _EXTRA else None
        tags.set_cutoff(tag_id, _usual(tag.name) + _EXTRA.get(kept, 0.0), kept)


def level_of(tag: Tag) -> str:
    return tag.level or "normal"


# ---- finding ----


def is_waiting(settings: Settings, conn: sqlite3.Connection) -> bool:
    """Photos that haven't been described yet, or not compared with the present list of tags."""
    if not settings.find_things:
        return False
    vectors = VectorRepository(conn)
    return bool(vectors.missing_count() or vectors.untagged_count(version(conn)))


def look_job(settings: Settings, model: PictureProvider) -> Job:
    """Describes new photos and then tags them."""

    def _job(progress: JobProgress, control: threading.Event) -> None:
        progress.kind = JobKind.LOOK
        if not model.is_ready():
            progress.current_file = "download"

            def _downloaded(done: int, total: int) -> None:
                control.wait()
                progress.done, progress.total = done, total

            model.fetch(_downloaded)
        with closing(get_write_connection(settings.db_path)) as conn:
            folders = [s.path for s in SourceRepository(conn).all() if s.connected]
            run_look_pass(folders, VectorRepository(conn), model, progress, control)
            progress.kind = JobKind.TAG
            run_tag_pass(PhotoRepository(conn), model, version(conn), progress, control)
            PeopleRepository(conn).set_aside_who_is_nobody(_NOBODY)
            progress.kind, progress.total = JobKind.EVENTS, None
            find_events(EventRepository(conn))  # now that it is known what the photos show

    return _job


# ---- reading ----


def tags_page(settings: Settings) -> TagsPage:
    """Safe to call from a worker thread: it uses its own connection."""
    with closing(get_read_connection(settings.db_path)) as conn:
        tags = TagRepository(conn)
        counted, covers, maybe = tags.all_tags(), tags.covers(), tags.maybe_counts()
        close = {i: tags.maybe(i, 1) for i in maybe if i not in covers}
    page = TagsPage()
    by_group: dict[str, list[TagCard]] = {}
    for tag, n in counted:
        waiting = maybe.get(tag.id, 0) if tag.looked_for else 0
        if tag.phrases and not tag.looked_for:
            page.off += 1
        if n or waiting:
            cover = covers.get(tag.id) or next(iter(close.get(tag.id, [])), None)
            by_group.setdefault(tag.grouping or OWN, []).append(TagCard(tag, n, cover, waiting))
        elif tag.looked_for:
            page.empty += 1
    page.groups = [(g, by_group[g]) for g in (OWN, *GROUPS) if g in by_group]
    return page


# ---- answering ----


def answer(tag_id: int, photo_id: int, fits: bool, tags: TagRepository) -> None:
    """The user says whether a tag fits a photo. That answer is never overruled."""
    if fits:
        tags.add(photo_id, tag_id)
    else:
        tags.remove(photo_id, tag_id)
        tags.suppress(photo_id, tag_id)


def apply(photo_ids: list[int], add: list[str], remove: list[str], tags: TagRepository) -> None:
    for name in add:
        tag = tags.get_or_create(name)
        for photo_id in photo_ids:
            tags.add(photo_id, tag.id)
    for name in remove:
        found = tags.find(name)
        for photo_id in photo_ids if found else ():
            assert found is not None
            tags.remove(photo_id, found.id)
            tags.suppress(photo_id, found.id)
