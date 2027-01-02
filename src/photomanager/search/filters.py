from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from typing import Any


@dataclass
class DateRange:
    start: date | None = None
    end: date | None = None


@dataclass
class FilterSet:
    date_range: DateRange | None = None
    place: str | None = None
    tags: list[str] = field(default_factory=list)
    people: list[int] = field(default_factory=list)  # every one of them is in the photo
    camera: str | None = None
    favorite_only: bool = False
    semantic_query: str | None = None
    candidate_ids: list[int] | None = None  # set by services.photos when semantic_query is active

    def where_clause(self) -> tuple[str, list[Any]]:
        from photomanager.search.query_builder import build_where
        return build_where(self)


@dataclass
class Page:
    offset: int = 0
    limit: int = 50
