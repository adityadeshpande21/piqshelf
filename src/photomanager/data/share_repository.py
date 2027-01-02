from __future__ import annotations

import sqlite3
from collections.abc import Iterable
from datetime import UTC, datetime

from photomanager.domain.entities import Photo
from photomanager.search.query_builder import here


class ShareRepository:
    """Remembers which photos each person has been sent."""

    def __init__(self, conn: sqlite3.Connection) -> None:
        self._conn = conn

    def mark(self, person_id: int, photo_ids: Iterable[int]) -> None:
        now = int(datetime.now(tz=UTC).timestamp())
        with self._conn:
            self._conn.executemany(
                "INSERT INTO shared_photo(person_id, photo_id, sent_at) VALUES (?, ?, ?) "
                "ON CONFLICT(person_id, photo_id) DO UPDATE SET sent_at = excluded.sent_at",
                [(person_id, photo_id, now) for photo_id in photo_ids],
            )

    def last_sent(self, person_id: int) -> datetime | None:
        row = self._conn.execute(
            "SELECT MAX(sent_at) AS at FROM shared_photo WHERE person_id = ?", (person_id,)
        ).fetchone()
        return datetime.fromtimestamp(row["at"]).astimezone() if row["at"] else None

    def photo_ids(self, person_id: int, only_new: bool) -> list[int]:
        """A person's photos, newest first. only_new leaves out what they already have."""
        rows = self._conn.execute(
            f"SELECT p.id FROM photo p WHERE {here('p')} "
            "AND p.id IN (SELECT photo_id FROM face WHERE person_id = ?1) "
            + (
                "AND NOT EXISTS (SELECT 1 FROM shared_photo s WHERE s.person_id = ?1 AND s.photo_id = p.id) "
                if only_new
                else ""
            )
            + "ORDER BY p.taken_at DESC NULLS LAST, p.id DESC",
            (person_id,),
        ).fetchall()
        return [r["id"] for r in rows]

    def new_counts(self) -> dict[int, int]:
        """For everyone who was sent photos before: how many they don't have yet (often 0)."""
        sent = self._conn.execute("SELECT DISTINCT person_id FROM shared_photo").fetchall()
        rows = self._conn.execute(
            "SELECT f.person_id AS person, COUNT(DISTINCT f.photo_id) AS n FROM face f "
            f"JOIN photo p ON p.id = f.photo_id AND {here('p')} "
            "WHERE f.person_id IN (SELECT DISTINCT person_id FROM shared_photo) "
            "AND NOT EXISTS (SELECT 1 FROM shared_photo s WHERE s.person_id = f.person_id AND s.photo_id = f.photo_id) "
            "GROUP BY f.person_id"
        ).fetchall()
        return {r["person_id"]: 0 for r in sent} | {r["person"]: r["n"] for r in rows}

    def photos(self, photo_ids: list[int]) -> list[Photo]:
        from photomanager.data.photo_repository import PhotoRepository

        repo = PhotoRepository(self._conn)
        return [p for p in map(repo.get, photo_ids) if p is not None]
