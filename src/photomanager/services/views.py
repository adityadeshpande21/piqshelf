"""What a page shows: the photos that fit a set of filters, cut into months, and the search box
that turns words into those filters."""

from __future__ import annotations

import calendar
import re
import secrets
import sqlite3
import threading
from collections import OrderedDict
from dataclasses import dataclass, field
from datetime import date

import numpy as np

from photomanager.ai.protocols import PictureProvider, Vectors
from photomanager.config.settings import Settings
from photomanager.data.connection import get_read_connection
from photomanager.data.event_repository import EventRepository
from photomanager.data.folder_repository import FolderRepository, total, tree
from photomanager.data.people_repository import PeopleRepository
from photomanager.data.source_repository import SourceRepository
from photomanager.data.tag_repository import TagRepository
from photomanager.data.vector_repository import VectorRepository
from photomanager.data.wall_repository import NO_DATE, Row, WallRepository
from photomanager.domain.entities import Folder
from photomanager.domain.marathi_words import BACKGROUND as MARATHI
from photomanager.domain.tag_catalog import CATALOG, CLUTTER, FESTIVALS, FUNCTIONS
from photomanager.indexing.look_pipeline import everything_else
from photomanager.search.filters import DateRange, FilterSet
from photomanager.search.marathi import in_english, is_marathi
from photomanager.search.semantic import PictureIndex

_KEPT_VIEWS = 24
_FITS = 0.045  # how well a photo has to fit a description to be shown
_MONTHS = {
    name.lower(): n for n in range(1, 13) for name in (calendar.month_name[n], calendar.month_abbr[n])
} | dict(
    zip(
        ("जानेवारी", "फेब्रुवारी", "मार्च", "एप्रिल", "मे", "जून", "जुलै", "ऑगस्ट", "सप्टेंबर", "ऑक्टोबर", "नोव्हेंबर", "डिसेंबर"),
        range(1, 13),
        strict=True,
    )
)
_MARATHI_DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")
# Words that join the others and mean nothing by themselves.
_SMALL = {"and", "with", "in", "at", "on", "of", "the", "a", "from", "photos", "photo", "pictures", "आणि", "मध्ये", "चे", "ची", "चा", "फोटो"}

_SCENES = {c.name for c in CATALOG if c.group not in (FESTIVALS, FUNCTIONS, CLUTTER)}


@dataclass
class Section:
    key: str
    label: str
    count: int


@dataclass
class View:
    key: str
    filters: FilterSet
    sections: list[Section]
    ids: list[int] | None = None  # a fixed list, such as the best matches for a description

    @property
    def total(self) -> int:
        return sum(s.count for s in self.sections)


@dataclass(frozen=True)
class Suggestion:
    kind: str  # person, tag, event, folder, place, year, words, looks
    label: str
    value: str
    note: str = ""


@dataclass
class Choices:
    """What the search box and the filter menus offer."""

    people: list[tuple[int, str, int]] = field(default_factory=list)
    tags: list[tuple[str, str | None, int]] = field(default_factory=list)
    places: list[tuple[str, int]] = field(default_factory=list)
    years: list[tuple[int, int]] = field(default_factory=list)
    cameras: list[tuple[str, int]] = field(default_factory=list)
    folders: list[tuple[int, str, str]] = field(default_factory=list)  # source, rel, name
    events: list[tuple[int, str, str]] = field(default_factory=list)  # event, name, days
    other_words: dict[str, str] = field(default_factory=dict)  # "ganpati" -> "Ganeshotsav"


class Views:
    """Keeps the views that are open. Safe to use from several threads: photos are fetched by
    the window while the app does other things."""

    def __init__(self, settings: Settings, model: PictureProvider) -> None:
        self._settings, self._model = settings, model
        self._index = PictureIndex(settings.app_data_dir)
        self._open: OrderedDict[str, View] = OrderedDict()
        self._lock = threading.Lock()
        self._local = threading.local()
        self._else: Vectors | None = None
        self._else_marathi: Vectors | None = None

    def conn(self) -> sqlite3.Connection:
        """One connection for each thread, for reading."""
        conn: sqlite3.Connection | None = getattr(self._local, "conn", None)
        if conn is None:
            conn = self._local.conn = get_read_connection(self._settings.db_path)
        return conn

    def _walls(self) -> WallRepository:
        return WallRepository(self.conn())

    def _keep(self, view: View) -> View:
        with self._lock:
            self._open[view.key] = view
            while len(self._open) > _KEPT_VIEWS:
                self._open.popitem(last=False)
        return view

    def get(self, key: str) -> View | None:
        with self._lock:
            return self._open.get(key)

    def show(self, filters: FilterSet) -> View:
        filters = filters.but(tags=list(filters.tags), people=list(filters.people))
        if filters.semantic_query:
            return self.show_ids(self.looks_like(filters), "Best matches", filters)
        sections = [Section(k, month_label(k), n) for k, n in self._walls().sections(filters)]
        return self._keep(View(secrets.token_urlsafe(9), filters, sections))

    def show_ids(self, ids: list[int], label: str = "", filters: FilterSet | None = None) -> View:
        sections = [Section("list", label, len(ids))] if ids else []
        return self._keep(View(secrets.token_urlsafe(9), filters or FilterSet(), sections, ids))

    def looks_like(self, filters: FilterSet, limit: int = 300) -> list[int]:
        """The photos that fit the description best, among those that fit the other filters."""
        assert filters.semantic_query
        conn = self.conn()
        rest = filters.but(semantic_query=None)
        among = np.array(WallRepository(conn).ids(rest), np.int64)
        wanted = self._what_sets_apart(filters.semantic_query)
        ids, scores = self._index.search(wanted.astype(np.float32), VectorRepository(conn), limit, among)
        # Show what fits, not the nearest thing there is; but never an empty page for a fair try.
        good = int((scores >= max(_FITS, 0.55 * float(scores[0]))).sum()) if ids else 0
        return ids[: max(good, 12)]

    def _what_sets_apart(self, query: str) -> Vectors:
        """The description as the model sees it, without what it shares with all others."""
        if self._else is None:
            self._else = everything_else(self._model)
        english, unknown = in_english(query) if is_marathi(query) else (query, [])
        parts = []
        if english:
            parts.append(self._model.words([english, f"a photo of {english}"]).mean(0) - self._else)
        if unknown or not english:  # the model knows some Marathi by itself
            if self._else_marathi is None:
                self._else_marathi = self._model.words([*MARATHI, *(c.marathi for c in CATALOG)]).mean(0)
            parts.append(self._model.words([query])[0] - self._else_marathi)
        return np.asarray(np.mean(parts, axis=0), np.float32)

    # ---- a view, piece by piece ----

    def rows(self, view: View, section: str, offset: int, limit: int) -> list[Row]:
        if view.ids is not None:
            return self._walls().rows_of(view.ids[offset : offset + limit])
        return self._walls().rows(view.filters, section, offset, limit)

    def ids(self, view: View, first: int = 0, last: int | None = None) -> list[int]:
        """The photos from one place in the view up to and including another."""
        last = view.total - 1 if last is None else min(last, view.total - 1)
        if view.ids is not None:
            return view.ids[first : last + 1]
        found: list[int] = []
        start = 0
        for section in view.sections:
            low, high = max(first, start) - start, min(last, start + section.count - 1) - start
            if low <= high:
                found += self._walls().ids(view.filters, section.key, low, high - low + 1)
            start += section.count
        return found

    def at(self, view: View, index: int) -> int | None:
        found = self.ids(view, index, index) if 0 <= index < view.total else []
        return found[0] if found else None

    # ---- folders ----

    def folder_counts(self) -> dict[int, dict[str, int]]:
        return FolderRepository(self.conn()).counts()

    def folder_covers(self, source_id: int, rels: list[str]) -> dict[str, int]:
        return FolderRepository(self.conn()).covers(source_id, rels)

    # ---- searching ----

    def choices(self) -> Choices:
        conn = self.conn()
        walls, tags = self._walls(), TagRepository(conn)
        found = Choices(
            people=[(p.id, p.name, p.photo_count) for p in PeopleRepository(conn).named() if p.name],
            tags=[(t.name, t.other_name, n) for t, n in tags.all_tags() if n],
            places=walls.places(),
            years=walls.years(),
            cameras=walls.cameras(),
            events=[(e.id, e.name, e.days) for e in EventRepository(conn).all()],
        )
        known = {name for name, _, _ in found.tags}
        for c in CATALOG:
            if c.name in known:
                found.other_words |= {word.lower(): c.name for word in (*c.also, c.marathi)}
        for source in SourceRepository(conn).all():
            found.folders.append((source.id, "", source.label))
        seen: set[tuple[int, str]] = set()
        for source_id, counts in self.folder_counts().items():
            for rel in counts:
                parts = rel.rstrip("/").split("/") if rel else []
                for depth in range(1, len(parts) + 1):
                    path = "/".join(parts[:depth]) + "/"
                    if (source_id, path) not in seen:
                        seen.add((source_id, path))
                        found.folders.append((source_id, path, parts[depth - 1]))
        return found

    def suggest(self, text: str, choices: Choices, described: bool) -> list[Suggestion]:
        """A few of each kind, names that begin with the text first."""
        wanted = " ".join(text.split()).casefold()
        if not wanted:
            return []

        def rank(*names: str | None) -> int | None:
            best = None
            for name in names:
                low = (name or "").casefold()
                where = 0 if low.startswith(wanted) else 1 if f" {wanted}" in low else 2 if wanted in low else None
                if where is not None and (best is None or where < best):
                    best = where
            return best

        def pick(items: list[tuple[int | None, int, Suggestion]], limit: int) -> list[Suggestion]:
            return [s for _, _, s in sorted(((r, -n, s) for r, n, s in items if r is not None), key=lambda i: i[:2])][:limit]

        words: dict[str, list[str]] = {}
        for word, name in choices.other_words.items():
            words.setdefault(name, []).append(word)
        found = pick(
            [(rank(name), n, Suggestion("person", name, str(i), f"{n:,} photos")) for i, name, n in choices.people], 4
        )
        found += pick(
            [
                (rank(name, other, *words.get(name, ())), n, Suggestion("tag", name, name, other or ""))
                for name, other, n in choices.tags
            ],
            4,
        )
        found += pick([(rank(name), 0, Suggestion("event", name, str(i), days)) for i, name, days in choices.events], 4)
        found += pick([(rank(place), n, Suggestion("place", place, place, f"{n:,} photos")) for place, n in choices.places], 3)
        found += pick(
            [
                (rank(name), 0, Suggestion("folder", name, f"{source}:{rel}", _above(rel)))
                for source, rel, name in choices.folders
            ],
            4,
        )
        digits = wanted.translate(_MARATHI_DIGITS)
        found += [
            Suggestion("year", str(y), str(y), f"{n:,} photos")
            for y, n in choices.years if digits.isdigit() and str(y).startswith(digits)
        ][:3]
        if described:
            found.append(Suggestion("looks", text.strip(), text.strip(), "Photos that look like this"))
        found.append(Suggestion("words", text.strip(), text.strip(), "In the name of a file or folder"))
        return found

    def understand(self, text: str, choices: Choices, described: bool = True) -> tuple[FilterSet, str]:
        """Turns "Aaji Diwali 2019 garden" into a person, a tag and a year, and returns the
        words that are left ("garden"). `described`: they can be searched as a description."""
        words = re.findall(r"[^\s,;]+", text)
        people = {name.casefold(): i for i, name, _ in choices.people}
        tags = {name.casefold(): name for name, _, _ in choices.tags}
        tags |= {other.casefold(): name for name, other, _ in choices.tags if other}
        tags |= {word.casefold(): name for word, name in choices.other_words.items()}
        places = {place.casefold(): place for place, _ in reversed(choices.places)}
        places |= {place.split(",")[0].strip().casefold(): place.split(",")[0].strip() for place, _ in reversed(choices.places)}

        filters = FilterSet()
        left: list[tuple[str, str | None]] = []  # (word, the tag it is)
        year = month = 0
        i = 0
        while i < len(words):
            for size in range(min(4, len(words) - i), 0, -1):
                phrase = " ".join(words[i : i + size]).casefold()
                number = phrase.translate(_MARATHI_DIGITS)
                if phrase in people:
                    filters.people.append(people[phrase])
                elif phrase in tags:
                    left.append((" ".join(words[i : i + size]), tags[phrase]))
                elif re.fullmatch(r"(19|20)\d\d", number):
                    year = int(number)
                elif phrase in _MONTHS and not month:
                    month = _MONTHS[phrase]
                elif phrase in places and not filters.place:
                    filters.place = places[phrase]
                else:
                    continue
                i += size
                break
            else:
                if words[i].casefold() not in _SMALL:
                    left.append((words[i], None))
                i += 1
        if year:
            filters.date_range = DateRange(
                date(year, month or 1, 1), date(year, month or 12, calendar.monthrange(year, month or 12)[1])
            )
        elif month:
            left.insert(0, (calendar.month_name[month], None))  # "May" alone could be a name
        # "beach" means the tag. In "children at the beach" it is part of a description: asking for
        # the tag as well would leave out every photo the tag missed.
        described = described and any(tag is None for _, tag in left)
        rest = [w for w, tag in left if tag is None or (described and tag in _SCENES)]
        filters.tags = list(dict.fromkeys(t for _, t in left if t and not (described and t in _SCENES)))
        return filters, " ".join(rest)


def _above(rel: str) -> str:
    return " / ".join(rel.rstrip("/").split("/")[:-1])


def folders_in(counts: dict[int, dict[str, int]], source_id: int, rel: str) -> list[Folder]:
    return tree(counts.get(source_id, {}), source_id, rel)


def photos_in(counts: dict[int, dict[str, int]], source_id: int, rel: str = "") -> int:
    return total(counts.get(source_id, {}), rel)


def month_label(key: str) -> str:
    if key == NO_DATE:
        return "No date"
    if re.fullmatch(r"\d{4}-\d\d", key):
        return f"{calendar.month_name[int(key[5:])]} {key[:4]}"
    return ""
