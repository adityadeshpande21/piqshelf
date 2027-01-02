from __future__ import annotations

import sqlite3
from datetime import UTC, datetime

from photomanager.domain.entities import Album, Photo
from photomanager.search.filters import Page
from photomanager.search.query_builder import here


class AlbumRepository:
    def __init__(self, conn: sqlite3.Connection) -> None:
        self._conn = conn

    def _row_to_album(self, row: sqlite3.Row) -> Album:
        return Album(
            id=row["id"],
            name=row["name"],
            created_at=datetime.fromtimestamp(row["created_at"], tz=UTC),
        )

    def create(self, name: str) -> Album:
        now_ts = int(datetime.now(tz=UTC).timestamp())
        cur = self._conn.execute(
            "INSERT INTO album(name, created_at) VALUES(?, ?)", (name, now_ts)
        )
        self._conn.commit()
        row = self._conn.execute(
            "SELECT * FROM album WHERE id = ?", (cur.lastrowid,)
        ).fetchone()
        return self._row_to_album(row)

    def rename(self, album_id: int, name: str) -> None:
        self._conn.execute("UPDATE album SET name = ? WHERE id = ?", (name, album_id))
        self._conn.commit()

    def delete(self, album_id: int) -> None:
        # CASCADE deletes album_photo rows; photo rows are never touched
        self._conn.execute("DELETE FROM album WHERE id = ?", (album_id,))
        self._conn.commit()

    def get(self, album_id: int) -> Album | None:
        row = self._conn.execute(
            "SELECT * FROM album WHERE id = ?", (album_id,)
        ).fetchone()
        return self._row_to_album(row) if row else None

    def list_all(self) -> list[tuple[Album, int]]:
        rows = self._conn.execute(
            """
            SELECT a.*, COUNT(ap.photo_id) AS photo_count
            FROM album a
            LEFT JOIN album_photo ap ON a.id = ap.album_id
            GROUP BY a.id
            ORDER BY a.created_at DESC
            """
        ).fetchall()
        return [(self._row_to_album(r), r["photo_count"]) for r in rows]

    def add_photo(self, album_id: int, photo_id: int) -> None:
        now_ts = int(datetime.now(tz=UTC).timestamp())
        self._conn.execute(
            "INSERT OR IGNORE INTO album_photo(album_id, photo_id, added_at) VALUES(?, ?, ?)",
            (album_id, photo_id, now_ts),
        )
        self._conn.commit()

    def remove_photo(self, album_id: int, photo_id: int) -> None:
        self._conn.execute(
            "DELETE FROM album_photo WHERE album_id = ? AND photo_id = ?",
            (album_id, photo_id),
        )
        self._conn.commit()

    def photos_in(self, album_id: int, page: Page) -> list[Photo]:
        from photomanager.data.photo_repository import _row_to_photo
        rows = self._conn.execute(
            f"""
            SELECT p.* FROM photo p
            JOIN album_photo ap ON p.id = ap.photo_id
            WHERE ap.album_id = ? AND {here('p')}
            ORDER BY ap.added_at DESC
            LIMIT ? OFFSET ?
            """,
            (album_id, page.limit, page.offset),
        ).fetchall()
        return [_row_to_photo(r) for r in rows]

    def count_in(self, album_id: int) -> int:
        row = self._conn.execute(
            "SELECT COUNT(*) FROM album_photo ap JOIN photo p ON p.id = ap.photo_id "
            f"WHERE ap.album_id = ? AND {here('p')}",
            (album_id,),
        ).fetchone()
        return int(row[0])

    def albums_for_photo(self, photo_id: int) -> list[Album]:
        rows = self._conn.execute(
            """
            SELECT a.* FROM album a
            JOIN album_photo ap ON a.id = ap.album_id
            WHERE ap.photo_id = ?
            ORDER BY a.name
            """,
            (photo_id,),
        ).fetchall()
        return [self._row_to_album(r) for r in rows]
