from __future__ import annotations

from datetime import UTC, datetime, time
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from photomanager.search.filters import FilterSet


def here(table: str = "") -> str:
    """SQL for "this photo can be opened now": it is indexed and its drive isn't away."""
    dot = f"{table}." if table else ""
    return (
        f"{dot}status = 'indexed' AND "
        f"{dot}source_id NOT IN (SELECT id FROM source WHERE connected = 0)"
    )


def below(source_id: int, rel: str, table: str = "f") -> tuple[str, list[Any]]:
    """SQL for a folder and every folder inside it. `rel` ends with a slash, and "0" is the
    character after it, so the whole branch is one range of the index."""
    if not rel:
        return f"{table}.source_id = ?", [source_id]
    return f"{table}.source_id = ? AND {table}.rel >= ? AND {table}.rel < ?", [source_id, rel, rel[:-1] + "0"]


def _stamp(day: Any, at: time) -> int:
    # Photos keep the time on the wall where they were taken, stored as if it were UTC.
    return int(datetime.combine(day, at, tzinfo=UTC).timestamp())


def build_where(filters: FilterSet) -> tuple[str, list[Any]]:
    clauses: list[str] = [here()]
    params: list[Any] = []

    if filters.source_id is not None:
        if filters.folder:
            clause, values = below(filters.source_id, filters.folder)
            clauses.append(f"folder_id IN (SELECT f.id FROM folder f WHERE {clause})")
            params.extend(values)
        else:
            clauses.append("source_id = ?")
            params.append(filters.source_id)

    if filters.album_id is not None:
        clauses.append("id IN (SELECT photo_id FROM album_photo WHERE album_id = ?)")
        params.append(filters.album_id)

    if filters.event_id is not None:
        clauses.append("event_id = ?")
        params.append(filters.event_id)

    if filters.date_range is not None:
        if filters.date_range.start is not None:
            clauses.append("taken_at >= ?")
            params.append(_stamp(filters.date_range.start, time.min))
        if filters.date_range.end is not None:
            clauses.append("taken_at <= ?")
            params.append(_stamp(filters.date_range.end, time.max))

    if filters.place:
        clauses.append("place LIKE ?")
        params.append(f"%{filters.place}%")

    for name in filters.tags:
        clauses.append(
            "id IN (SELECT pt.photo_id FROM photo_tag pt JOIN tag t ON pt.tag_id = t.id WHERE t.name_lower = ?)"
        )
        params.append(name.lower())

    for person_id in filters.people:
        clauses.append("id IN (SELECT photo_id FROM face WHERE person_id = ?)")
        params.append(person_id)

    if filters.camera:
        clauses.append("camera = ?")
        params.append(filters.camera)

    if filters.favorite_only:
        clauses.append("favorite = 1")

    for word in (filters.words or "").split():
        like = "%" + word.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
        clauses.append("(filename LIKE ? ESCAPE '\\' OR folder_id IN (SELECT id FROM folder WHERE rel LIKE ? ESCAPE '\\'))")
        params.extend((like, like))

    if filters.candidate_ids is not None:
        if not filters.candidate_ids:
            clauses.append("0")  # no candidates -> short-circuit to an empty result
        else:
            placeholders = ", ".join("?" * len(filters.candidate_ids))
            clauses.append(f"id IN ({placeholders})")
            params.extend(filters.candidate_ids)

    return " AND ".join(clauses), params
