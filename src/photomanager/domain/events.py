from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, date, datetime
from enum import StrEnum


class EventKind(StrEnum):
    FESTIVAL = "festival"
    FUNCTION = "function"  # a wedding, a munj, a birthday
    TRIP = "trip"  # more than a day away from home
    OUTING = "outing"  # a day out
    OTHER = "other"


@dataclass
class Event:
    id: int
    starts: int  # seconds, in the time of the place where it happened
    ends: int
    kind: str
    title: str  # what PiqShelf calls it
    place: str | None = None
    photos: int = 0
    cover_id: int | None = None
    own_title: str | None = None  # what the user calls it
    hidden: bool = False

    @property
    def name(self) -> str:
        return self.own_title or self.title

    @property
    def first_day(self) -> date:
        return datetime.fromtimestamp(self.starts, tz=UTC).date()

    @property
    def last_day(self) -> date:
        return datetime.fromtimestamp(self.ends, tz=UTC).date()

    @property
    def days(self) -> str:
        """12 May 2023, 12 to 15 May 2023, or 30 December 2023 to 2 January 2024"""
        a, b = self.first_day, self.last_day
        if a == b:
            return f"{a.day} {a:%B %Y}"
        if (a.year, a.month) == (b.year, b.month):
            return f"{a.day} to {b.day} {b:%B %Y}"
        if a.year == b.year:
            return f"{a.day} {a:%B} to {b.day} {b:%B %Y}"
        return f"{a.day} {a:%B %Y} to {b.day} {b:%B %Y}"
