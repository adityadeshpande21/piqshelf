"""Functions, festivals, trips and outings, as the Events pages show them."""

from __future__ import annotations

from contextlib import closing
from dataclasses import dataclass

from photomanager.config.settings import Settings
from photomanager.data.connection import get_read_connection, get_write_connection
from photomanager.data.event_repository import EventRepository
from photomanager.domain.events import Event


@dataclass
class EventPage:
    event: Event
    people: list[tuple[int, str, int]]  # who is in it: person, name, photos
    earlier: Event | None
    later: Event | None


def all_events(settings: Settings, hidden: bool = False) -> list[Event]:
    """Newest first. Safe to call from a worker thread."""
    with closing(get_read_connection(settings.db_path)) as conn:
        return EventRepository(conn).all(hidden)


def event_page(event_id: int, settings: Settings) -> EventPage | None:
    with closing(get_read_connection(settings.db_path)) as conn:
        events = EventRepository(conn)
        event = events.get(event_id)
        if event is None:
            return None
        order = events.all(event.hidden)
        at = next((n for n, e in enumerate(order) if e.id == event_id), 0)
        return EventPage(
            event,
            events.people_in(event_id),
            order[at + 1] if at + 1 < len(order) else None,
            order[at - 1] if at else None,
        )


def event_of(photo_id: int, settings: Settings) -> Event | None:
    with closing(get_read_connection(settings.db_path)) as conn:
        return EventRepository(conn).of_photo(photo_id)


def rename(event_id: int, title: str, settings: Settings) -> None:
    """An empty name brings back the one PiqShelf gave."""
    with closing(get_write_connection(settings.db_path)) as conn:
        EventRepository(conn).rename(event_id, " ".join(title.split()) or None)


def set_hidden(event_id: int, hidden: bool, settings: Settings) -> None:
    with closing(get_write_connection(settings.db_path)) as conn:
        EventRepository(conn).set_hidden(event_id, hidden)


def join(a: Event, b: Event, settings: Settings) -> None:
    """Two events were really one. Work.find_events puts them together."""
    with closing(get_write_connection(settings.db_path)) as conn:
        EventRepository(conn).keep_together(min(a.starts, b.starts), max(a.ends, b.ends))
