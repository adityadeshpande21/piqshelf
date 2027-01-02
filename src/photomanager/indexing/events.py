"""Finds the events in a library: functions, festivals, trips and outings.

People look for a photo by remembering when and where something happened, so this cuts the
years into what happened. First into sittings, without a long break in between. Sittings are
then joined when they clearly belong together: the days of a trip, the days of a festival, or
photos someone already put in one named folder. Whatever is left with too few photos is
everyday life, and stays out of the list.
"""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass
from datetime import UTC, date, datetime

import numpy as np
from numpy.typing import NDArray

from photomanager.data.event_repository import DatedPhotos, EventRepository
from photomanager.domain.events import Event, EventKind
from photomanager.domain.festivals import festival_on
from photomanager.domain.tag_catalog import CATALOG, FESTIVALS, FUNCTIONS, TRIPS

_BREAK = 5 * 3600  # a pause that ends a sitting
_FEW = 8  # fewer photos than this are not an event
_BUSY = 4
_TRIP_GAP, _FOLDER_GAP = 40 * 3600, 4 * 86400
_AWAY = 0.45  # degrees from home, about 50 km
_CELL = 0.3

_WEDDING = {"Wedding", "Haldi", "Mehendi", "Engagement"}  # often spread over several days

_GROUP = {c.name: c.group for c in CATALOG}
# A single photo of these says little about a whole day.
_WEAK = {"Dancing", "Fireworks", "Rangoli", "Group photo", "Children playing", "On stage"}
_SEASONAL = {c.season: c.name for c in CATALOG if c.season}
# Names of folders that phones, cameras and programs make, which say nothing about what happened.
_DULL = re.compile(
    r"(\d+[ _-]*)*(dcim|camera( roll| uploads)?|\d{3}[a-z_]{3,5}\d*|100\w*|photos?|pictures?|images?|img|pics|misc|new folder.*|"
    r"untitled.*|whats ?app.*|private|sent|received|downloads?|screenshots?|backup.*|phone.*|mobile.*|iphone.*|samsung.*|"
    r"dslr.*|raw|jpe?g|heic|canon.*|nikon.*|sony.*|go ?pro.*|drone.*|photographer|sd ?card.*|memory card.*|all|family|selfies?|edited|export(s|ed)?|import(s|ed)?|jan\w*|feb\w*|mar(ch)?|apr\w*|may|june?|july?|"
    r"aug\w*|sep\w*|oct\w*|nov\w*|dec\w*)?[ _-]*(\d+[ _-]*)*",
    re.IGNORECASE,
)
_DATE_IN_NAME = re.compile(r"^\s*(\d{4}([ ._-]\d{1,2}){0,2}|\d{1,2}[ ._-]\d{1,2}[ ._-]\d{2,4}|\d{8})[ ._-]*(?=\D)")


@dataclass
class _Sitting:
    first: int
    last: int  # both are places in the list of photos
    starts: int
    ends: int
    away: bool | None  # None: nothing says where it was
    spot: tuple[float, float] | None
    folder: str | None
    festival: str | None


def name_from_folder(rel: str) -> str | None:
    """What someone called this folder, if it says what happened: "2023-05 Kedar lagna/DSLR"
    gives "Kedar lagna". None for folders that were only named by a phone or a date."""
    for part in reversed([p for p in rel.split("/") if p]):
        name = " ".join(_DATE_IN_NAME.sub("", part).replace("_", " ").split()).strip(" -.")
        if len(name) >= 3 and not _DULL.fullmatch(name) and re.search(r"[^\W\d]", name):
            return name
    return None


def _home(photos: DatedPhotos) -> dict[int, tuple[float, float]]:
    """Where the family was on most days of each year."""
    known = ~np.isnan(photos.lat)
    year = (1970 + photos.taken / 31_556_952).astype(int)
    found: dict[int, tuple[float, float]] = {}
    days = photos.taken // 86400
    for y in np.unique(year[known]):
        mask = known & (np.abs(year - y) <= 1)
        cells = np.stack([np.floor(photos.lat[mask] / _CELL), np.floor(photos.lon[mask] / _CELL), days[mask]], axis=1)
        cells = np.unique(cells, axis=0)[:, :2]
        spots, counts = np.unique(cells, axis=0, return_counts=True)
        if counts.max() >= 5:
            best = spots[counts.argmax()]
            near = mask & (np.floor(photos.lat / _CELL) == best[0]) & (np.floor(photos.lon / _CELL) == best[1])
            found[int(y)] = (float(np.median(photos.lat[near])), float(np.median(photos.lon[near])))
    return found


def _day(stamp: int) -> date:
    return datetime.fromtimestamp(stamp, tz=UTC).date()


def _evening(stamp: int) -> date:
    """The day something belongs to: a function that goes on after midnight is still the
    evening before."""
    return _day(stamp - 4 * 3600)


def _sittings(photos: DatedPhotos, folders: dict[int, str | None]) -> list[_Sitting]:
    home = _home(photos)
    cuts = np.flatnonzero(np.diff(photos.taken) > _BREAK) + 1
    found = []
    for first, end in zip([0, *cuts], [*cuts, len(photos.taken)], strict=True):
        starts, ends = int(photos.taken[first]), int(photos.taken[end - 1])
        lat, lon = photos.lat[first:end], photos.lon[first:end]
        known = ~np.isnan(lat)
        spot = (float(np.median(lat[known])), float(np.median(lon[known]))) if known.any() else None
        base = home.get(_day(starts).year)
        away = max(abs(spot[0] - base[0]), abs(spot[1] - base[1])) > _AWAY if spot and base else None
        ids, counts = np.unique(photos.folder[first:end], return_counts=True)
        named: Counter[str] = Counter()
        for folder_id, n in zip(ids, counts, strict=True):
            name = folders.get(int(folder_id))
            if name:
                named[name] += int(n)
        top = named.most_common(1)
        folder = top[0][0] if top and top[0][1] >= 0.6 * (end - first) else None
        found.append(
            _Sitting(int(first), int(end), starts, ends, away, spot, folder, festival_on(_evening(starts)))
        )
    return found


def _belong(a: _Sitting, b: _Sitting, spans: list[tuple[int, int]]) -> bool:
    if any(s <= a.starts and b.ends <= e for s, e in spans):
        return True
    gap = b.starts - a.ends
    came_or_went = bool(a.away) != bool(b.away) and None not in (a.away, b.away)
    same_folder = not (a.folder and b.folder) or a.folder == b.folder
    if _evening(a.starts) == _evening(b.starts) and same_folder and not came_or_went:
        return True  # a morning function and the dinner after it
    if a.folder or b.folder:
        return a.folder == b.folder and gap <= _FOLDER_GAP
    if a.away and b.away is not False and gap <= _TRIP_GAP:
        return True
    if a.away is None and b.away and gap <= _TRIP_GAP // 2:
        return True
    # Days of a festival at home, but not a photo here and there in the same fortnight.
    both_busy = min(a.last - a.first, b.last - b.first) >= _BUSY
    return bool(a.festival and a.festival == b.festival and gap <= _TRIP_GAP and both_busy and not (a.away or b.away))


def _city(places: dict[str, int], total: int) -> str | None:
    if not places:
        return None
    name, n = max(places.items(), key=lambda i: i[1])
    return name.split(",")[0].strip() if n >= 0.25 * sum(places.values()) and sum(places.values()) >= 0.2 * total else None


def _said(name: str) -> str | None:
    """Whether a name speaks of a festival or a function."""
    low = f" {name.casefold()} "
    for c in CATALOG:
        telling = c.group in (FESTIVALS, FUNCTIONS) and c.name not in _WEAK
        if telling and any(f" {word.casefold()} " in low for word in (c.name, c.marathi, *c.also)):
            return c.group
    return None


def _describe(
    sittings: list[_Sitting], total: int, tags: dict[str, int], places: dict[str, int]
) -> tuple[str, str, str | None]:
    """(kind, title, place)"""
    city = _city(places, total)
    nights = (_day(sittings[-1].ends) - _day(sittings[0].starts)).days
    away = sum(s.last - s.first for s in sittings if s.away) >= total / 2
    year = _day(sittings[0].starts).year
    folder = Counter(s.folder for s in sittings for _ in range(s.last - s.first)).most_common(1)[0][0]

    festival = Counter(s.festival for s in sittings if s.festival).most_common(1)
    season = festival[0][0] if festival else None
    shows = lambda name, share=0.06: tags.get(name, 0) >= max(2, share * total)  # noqa: E731
    trip = away and nights >= 1
    # On a trip it takes more than a few lamps to make it a festival.
    celebrated = bool(season and shows(_SEASONAL.get(season, ""), 0.35 if trip else 0.03))

    functions = sorted(
        (n, name) for name, n in tags.items()
        if _GROUP.get(name) == FUNCTIONS and name not in _WEAK and n >= max(3, 0.08 * total)
    )
    sights = sorted((n, name) for name, n in tags.items() if _GROUP.get(name) == TRIPS and n >= max(3, 0.12 * total))
    function = functions[-1][1] if functions else None
    if any(name == "Wedding" for _, name in functions) and function in _WEDDING:
        function = "Wedding"

    said = _said(folder) if folder else None  # "Soham birthday" says enough
    kind = (
        EventKind.FUNCTION if said == FUNCTIONS
        else EventKind.FESTIVAL if said == FESTIVALS
        else EventKind.FUNCTION if function and not celebrated
        else EventKind.FESTIVAL if celebrated
        else EventKind.TRIP if trip
        else EventKind.FESTIVAL if any(_GROUP.get(t) == FESTIVALS and t not in _WEAK and shows(t, 0.15) for t in tags)
        else EventKind.OUTING if away or sights
        else EventKind.OTHER
    )
    if folder:
        title = folder
    elif kind is EventKind.FESTIVAL:
        name = season if celebrated else max(
            (t for t in tags if _GROUP.get(t) == FESTIVALS and t not in _WEAK), key=lambda t: tags[t]
        )
        title = f"{name} {year}"
    elif function:
        title = f"{function} in {city}" if city else function
    elif kind is EventKind.TRIP:
        title = f"Trip to {city}" if city else "Trip"
    elif kind is EventKind.OUTING and sights:
        title = f"{sights[-1][1]}, {city}" if city else sights[-1][1]
    elif kind is EventKind.OUTING:
        title = f"Day out in {city}" if city else "Day out"
    elif tags and (best := max(tags.items(), key=lambda t: t[1]))[1] >= max(3, 0.3 * total):
        title = f"{best[0]}, {city}" if city else best[0]
    else:
        title = f"Photos from {city}" if city else f"{_day(sittings[0].starts):%A}"
    return kind, title, city


def find_events(repo: EventRepository) -> int:
    """Works out all events again. An event that is still there keeps its id, and so the name
    the user gave it. Returns how many there are."""
    photos = repo.dated()
    if not len(photos.ids):
        repo.replace([], {}, [e.id for e in [*repo.all(), *repo.all(hidden=True)]])
        return 0
    names = {i: name_from_folder(rel) for i, (rel, _) in repo.folder_names().items()}
    spans = repo.spans()
    chains: list[list[_Sitting]] = []
    for sitting in _sittings(photos, names):
        if chains and _belong(chains[-1][-1], sitting, spans):
            chains[-1].append(sitting)
        else:
            chains.append([sitting])

    def tags_of(chain: list[_Sitting]) -> dict[str, int]:
        return repo.tags([int(i) for i in photos.ids[chain[0].first : chain[-1].last]])

    chains = [c for c in chains if c[-1].last - c[0].first >= _FEW]
    joined: list[tuple[list[_Sitting], dict[str, int]]] = []
    for chain in chains:
        tags = tags_of(chain)
        wedding = any(tags.get(t, 0) >= max(3, 0.08 * (chain[-1].last - chain[0].first)) for t in _WEDDING)
        if joined and wedding and chain[0].starts - joined[-1][0][-1].ends <= _TRIP_GAP:
            earlier, before_tags = joined[-1]
            if chain[0].folder == earlier[-1].folder and any(before_tags.get(t, 0) >= 3 for t in _WEDDING):
                joined[-1] = ([*earlier, *chain], {t: before_tags.get(t, 0) + tags.get(t, 0) for t in before_tags | tags})
                continue
        joined.append((chain, tags))

    now = np.zeros(len(photos.ids), np.int64)  # which event each photo belongs to
    used: set[int] = set()
    fresh = repo.next_id()
    events: list[Event] = []
    for chain, tags in joined:
        first, last = chain[0].first, chain[-1].last
        total = last - first
        before = photos.event[first:last]
        event_id = 0
        for old, _ in Counter(before[before > 0].tolist()).most_common():
            if old not in used:
                event_id = old
                break
        if not event_id:
            event_id, fresh = fresh, fresh + 1
        used.add(event_id)
        now[first:last] = event_id  # also the few photos between two days of one wedding
        ids = [int(i) for i in photos.ids[first:last]]
        kind, title, city = _describe(chain, total, tags, repo.places(ids))
        events.append(
            Event(event_id, chain[0].starts, chain[-1].ends, kind, title, city, total, repo.cover(ids))
        )
    changed: NDArray[np.bool_] = now != photos.event
    members = {int(e): photos.ids[changed & (now == e)] for e in np.unique(now[changed])}
    known = {e.id for e in [*repo.all(), *repo.all(hidden=True)]}
    repo.replace(events, members, known - used)
    return len(events)


