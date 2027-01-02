from __future__ import annotations

import sqlite3
from typing import Any

from photomanager.search.filters import FilterSet, Sort

NO_DATE = "none"
Row = tuple[int, float, int, str]  # photo id, width / height, favourite, picture version

_MONTH = "strftime('%Y-%m', taken_at, 'unixepoch')"
_ORDER = {
    Sort.NEWEST: "taken_at DESC, id DESC",
    Sort.OLDEST: "taken_at, id",
    Sort.ADDED: "id DESC",
    Sort.NAME: "filename COLLATE NOCASE, id",
}


class WallRepository:
    """The photos of a page, a stretch at a time, so that a million of them scroll smoothly."""

    def __init__(self, conn: sqlite3.Connection) -> None:
        self._conn = conn

    def sections(self, filters: FilterSet) -> list[tuple[str, int]]:
        """(month, photos in it) from top to bottom; one section when not sorted by date."""
        where, params = filters.where_clause()
        if filters.sort not in (Sort.NEWEST, Sort.OLDEST):
            n = self._conn.execute(f"SELECT COUNT(*) FROM photo WHERE {where}", params).fetchone()[0]
            return [("all", n)] if n else []
        rows = self._conn.execute(
            f"SELECT {_MONTH} AS month, COUNT(*) AS n FROM photo WHERE {where} GROUP BY month", params
        ).fetchall()
        dated = sorted(
            ((r["month"], r["n"]) for r in rows if r["month"]), reverse=filters.sort is Sort.NEWEST
        )
        return [*dated, *((NO_DATE, r["n"]) for r in rows if not r["month"])]

    @staticmethod
    def _part(filters: FilterSet, section: str) -> tuple[str, list[Any]]:
        where, params = filters.where_clause()
        if section == NO_DATE:
            return f"{where} AND taken_at IS NULL", params
        if section == "all":
            return where, params
        start = f"{section}-01"
        return (
            f"{where} AND taken_at >= CAST(strftime('%s', ?) AS INTEGER) "
            "AND taken_at < CAST(strftime('%s', ?, '+1 month') AS INTEGER)",
            [*params, start, start],
        )

    def rows(self, filters: FilterSet, section: str, offset: int, limit: int) -> list[Row]:
        where, params = self._part(filters, section)
        return [
            _row(r)
            for r in self._conn.execute(
                f"SELECT id, width, height, favorite, content_hash, thumb_path FROM photo WHERE {where} "
                f"ORDER BY {_ORDER[filters.sort]} LIMIT ? OFFSET ?",
                [*params, limit, offset],
            )
        ]

    def rows_of(self, photo_ids: list[int]) -> list[Row]:
        """These photos, in this order."""
        found: dict[int, Row] = {}
        for start in range(0, len(photo_ids), 500):
            part = photo_ids[start : start + 500]
            for r in self._conn.execute(
                "SELECT id, width, height, favorite, content_hash, thumb_path FROM photo "
                f"WHERE id IN ({', '.join('?' * len(part))})",
                part,
            ):
                found[r["id"]] = _row(r)
        return [found[i] for i in photo_ids if i in found]

    def ids(self, filters: FilterSet, section: str | None = None, offset: int = 0, limit: int = -1) -> list[int]:
        if section is None:
            where, params = filters.where_clause()
        else:
            where, params = self._part(filters, section)
        return [
            r[0]
            for r in self._conn.execute(
                f"SELECT id FROM photo WHERE {where} ORDER BY {_ORDER[filters.sort]} LIMIT ? OFFSET ?",
                [*params, limit, offset],
            )
        ]

    # ---- what there is to choose from ----

    def places(self, limit: int = 400) -> list[tuple[str, int]]:
        return self._counted("place", limit)

    def cameras(self, limit: int = 60) -> list[tuple[str, int]]:
        return self._counted("camera", limit)

    def _counted(self, column: str, limit: int) -> list[tuple[str, int]]:
        return [
            (r[0], r[1])
            for r in self._conn.execute(
                f"SELECT {column}, COUNT(*) AS n FROM photo WHERE status = 'indexed' AND {column} IS NOT NULL "
                f"GROUP BY {column} ORDER BY n DESC LIMIT ?",
                (limit,),
            )
        ]

    def years(self) -> list[tuple[int, int]]:
        rows = self._conn.execute(
            "SELECT CAST(strftime('%Y', taken_at, 'unixepoch') AS INTEGER) AS y, COUNT(*) FROM photo "
            "WHERE status = 'indexed' AND taken_at IS NOT NULL GROUP BY y ORDER BY y DESC"
        ).fetchall()
        return [(r[0], r[1]) for r in rows]


def _row(r: sqlite3.Row) -> Row:
    ratio = round(r["width"] / r["height"], 3) if r["width"] and r["height"] else 1.0
    return r["id"], min(4.0, max(0.25, ratio)), r["favorite"], r["content_hash"][:8] if r["thumb_path"] else ""
