from __future__ import annotations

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


def build_where(filters: FilterSet) -> tuple[str, list[Any]]:
    clauses: list[str] = [here()]
    params: list[Any] = []

    if filters.date_range is not None:
        dr = filters.date_range
        if dr.start is not None:
            import datetime
            start_ts = int(datetime.datetime.combine(dr.start, datetime.time.min).timestamp())
            clauses.append("taken_at >= ?")
            params.append(start_ts)
        if dr.end is not None:
            import datetime
            end_ts = int(datetime.datetime.combine(dr.end, datetime.time.max).timestamp())
            clauses.append("taken_at <= ?")
            params.append(end_ts)

    if filters.place:
        clauses.append("place LIKE ?")
        params.append(f"%{filters.place}%")

    if filters.tags:
        placeholders = ", ".join("?" * len(filters.tags))
        clauses.append(
            f"id IN ("
            f"SELECT photo_id FROM photo_tag pt "
            f"JOIN tag t ON pt.tag_id = t.id "
            f"WHERE t.name_lower IN ({placeholders}))"
        )
        params.extend(t.lower() for t in filters.tags)

    for person_id in filters.people:
        clauses.append("id IN (SELECT photo_id FROM face WHERE person_id = ?)")
        params.append(person_id)

    if filters.camera:
        clauses.append("camera = ?")
        params.append(filters.camera)

    if filters.favorite_only:
        clauses.append("favorite = 1")

    if filters.candidate_ids is not None:
        if not filters.candidate_ids:
            clauses.append("0")  # no candidates -> short-circuit to an empty result
        else:
            placeholders = ", ".join("?" * len(filters.candidate_ids))
            clauses.append(f"id IN ({placeholders})")
            params.extend(filters.candidate_ids)

    return " AND ".join(clauses), params
