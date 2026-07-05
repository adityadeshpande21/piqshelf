from __future__ import annotations

import sqlite3

from photomanager.domain.entities import Tag
from photomanager.domain.enums import TagSource


class TagRepository:
    def __init__(self, conn: sqlite3.Connection) -> None:
        self._conn = conn

    def _row_to_tag(self, row: sqlite3.Row) -> Tag:
        return Tag(id=row["id"], name=row["name"], name_lower=row["name_lower"])

    def get_or_create(self, name: str) -> Tag:
        name_lower = name.lower().strip()
        self._conn.execute(
            "INSERT OR IGNORE INTO tag(name, name_lower) VALUES(?, ?)",
            (name.strip(), name_lower),
        )
        self._conn.commit()
        row = self._conn.execute(
            "SELECT * FROM tag WHERE name_lower = ?", (name_lower,)
        ).fetchone()
        return self._row_to_tag(row)

    def get(self, tag_id: int) -> Tag | None:
        row = self._conn.execute("SELECT * FROM tag WHERE id = ?", (tag_id,)).fetchone()
        return self._row_to_tag(row) if row else None

    def tags_for(self, photo_id: int) -> list[Tag]:
        rows = self._conn.execute(
            "SELECT t.* FROM tag t JOIN photo_tag pt ON t.id = pt.tag_id WHERE pt.photo_id = ?",
            (photo_id,),
        ).fetchall()
        return [self._row_to_tag(r) for r in rows]

    def add(self, photo_id: int, tag_id: int, source: TagSource = TagSource.MANUAL) -> None:
        self._conn.execute(
            "INSERT OR IGNORE INTO photo_tag(photo_id, tag_id, source) VALUES(?, ?, ?)",
            (photo_id, tag_id, source.value),
        )
        self._conn.commit()

    def remove(self, photo_id: int, tag_id: int) -> None:
        self._conn.execute(
            "DELETE FROM photo_tag WHERE photo_id = ? AND tag_id = ?",
            (photo_id, tag_id),
        )
        self._conn.commit()

    def source_for(self, photo_id: int, tag_id: int) -> TagSource | None:
        row = self._conn.execute(
            "SELECT source FROM photo_tag WHERE photo_id = ? AND tag_id = ?",
            (photo_id, tag_id),
        ).fetchone()
        return TagSource(row["source"]) if row else None

    def suppress(self, photo_id: int, tag_id: int) -> None:
        self._conn.execute(
            "INSERT OR IGNORE INTO tag_suppression(photo_id, tag_id) VALUES(?, ?)",
            (photo_id, tag_id),
        )
        self._conn.commit()

    def is_suppressed(self, photo_id: int, tag_id: int) -> bool:
        row = self._conn.execute(
            "SELECT 1 FROM tag_suppression WHERE photo_id = ? AND tag_id = ?",
            (photo_id, tag_id),
        ).fetchone()
        return row is not None

    def all_tags(self) -> list[tuple[Tag, int]]:
        rows = self._conn.execute(
            """
            SELECT t.*, COUNT(pt.photo_id) AS photo_count
            FROM tag t
            LEFT JOIN photo_tag pt ON t.id = pt.tag_id
            GROUP BY t.id
            ORDER BY photo_count DESC, t.name_lower
            """
        ).fetchall()
        return [(self._row_to_tag(r), r["photo_count"]) for r in rows]
