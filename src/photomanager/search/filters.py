from __future__ import annotations

from dataclasses import dataclass, field, replace
from datetime import date
from enum import StrEnum
from typing import Any


@dataclass
class DateRange:
    start: date | None = None
    end: date | None = None


class Sort(StrEnum):
    NEWEST = "newest"
    OLDEST = "oldest"
    ADDED = "added"  # last added to the library first
    NAME = "name"


@dataclass
class FilterSet:
    """Which photos. Everything that is set has to be true of a photo."""

    date_range: DateRange | None = None
    place: str | None = None
    tags: list[str] = field(default_factory=list)
    people: list[int] = field(default_factory=list)  # every one of them is in the photo
    camera: str | None = None
    favorite_only: bool = False
    source_id: int | None = None
    folder: str = ""  # inside that source, ends with a slash
    album_id: int | None = None
    event_id: int | None = None
    words: str | None = None  # in the name of the file or of its folder
    semantic_query: str | None = None
    candidate_ids: list[int] | None = None  # set by services.views when semantic_query is active
    sort: Sort = Sort.NEWEST

    def where_clause(self) -> tuple[str, list[Any]]:
        from photomanager.search.query_builder import build_where
        return build_where(self)

    def but(self, **changes: Any) -> FilterSet:
        """The same, except for these."""
        return replace(self, **changes)

    @property
    def narrowed(self) -> bool:
        """More than just a folder or album was chosen."""
        return bool(
            self.date_range or self.place or self.tags or self.people or self.camera
            or self.favorite_only or self.words or self.semantic_query
        )


@dataclass
class Page:
    offset: int = 0
    limit: int = 50
