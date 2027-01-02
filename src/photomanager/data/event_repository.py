from __future__ import annotations

import sqlite3
from collections.abc import Iterable, Sequence
from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray

from photomanager.domain.events import Event


@dataclass
class DatedPhotos:
    """Every photo with a date, oldest first, as columns."""

    ids: NDArray[np.int64]
    taken: NDArray[np.int64]
    lat: NDArray[np.float32]
    lon: NDArray[np.float32]
    folder: NDArray[np.int64]
    event: NDArray[np.int64]


class EventRepository:
    """Functions, trips and outings: stretches of time with a name."""

    def __init__(self, conn: sqlite3.Connection) -> None:
        self._conn = conn

    def dated(self) -> DatedPhotos:
        rows = self._conn.execute(
            "SELECT id, taken_at, IFNULL(latitude, 'nan'), IFNULL(longitude, 'nan'), IFNULL(folder_id, 0), IFNULL(event_id, 0) "
            "FROM photo WHERE status = 'indexed' AND taken_at IS NOT NULL AND id NOT IN "
            "(SELECT pt.photo_id FROM photo_tag pt JOIN tag t ON t.id = pt.tag_id WHERE t.grouping = 'Paperwork and phone') "
            "ORDER BY taken_at, id"
        ).fetchall()
        n = len(rows)
        columns = list(zip(*rows, strict=True)) if rows else [()] * 6
        return DatedPhotos(
            np.fromiter(columns[0], np.int64, n), np.fromiter(columns[1], np.int64, n),
            np.array([float(v) for v in columns[2]], np.float32), np.array([float(v) for v in columns[3]], np.float32),
            np.fromiter(columns[4], np.int64, n), np.fromiter(columns[5], np.int64, n),
        )

    def folder_names(self) -> dict[int, tuple[str, str]]:
        """{folder: (its path inside the source, the name of the source)}"""
        return {
            r["id"]: (r["rel"], r["label"])
            for r in self._conn.execute("SELECT f.id, f.rel, s.label FROM folder f JOIN source s ON s.id = f.source_id")
        }

    def places(self, photo_ids: Sequence[int]) -> dict[str, int]:
        return self._count(photo_ids, "SELECT place, COUNT(*) FROM photo WHERE place IS NOT NULL AND id IN ({}) GROUP BY place")

    def tags(self, photo_ids: Sequence[int]) -> dict[str, int]:
        return self._count(
            photo_ids,
            "SELECT t.name, COUNT(*) FROM photo_tag pt JOIN tag t ON t.id = pt.tag_id WHERE pt.photo_id IN ({}) GROUP BY t.id",
        )

    def _count(self, photo_ids: Sequence[int], query: str) -> dict[str, int]:
        found: dict[str, int] = {}
        for start in range(0, len(photo_ids), 800):
            part = photo_ids[start : start + 800]
            for name, n in self._conn.execute(query.format(", ".join("?" * len(part))), part):
                found[name] = found.get(name, 0) + n
        return found

    def cover(self, photo_ids: Sequence[int]) -> int | None:
        """A favourite if there is one, else a photo with a few clear faces."""
        part = photo_ids[:: max(1, len(photo_ids) // 300)][:400]
        row = self._conn.execute(
            "SELECT p.id FROM photo p "
            f"WHERE p.id IN ({', '.join('?' * len(part))}) AND p.thumb_path > '' "
            "ORDER BY p.favorite DESC, "
            "MIN((SELECT COUNT(*) FROM face f WHERE f.photo_id = p.id AND f.score >= .8), 5) DESC, "
            "p.width >= p.height DESC, p.id LIMIT 1",
            part,
        ).fetchone()
        return int(row[0]) if row else None

    # ---- writing ----

    def replace(self, events: Iterable[Event], members: dict[int, NDArray[np.int64]], gone: Iterable[int]) -> None:
        """Stores the events, and which photos belong to each. `members` holds only changes."""
        with self._conn:
            self._conn.executemany(
                "INSERT INTO event(id, starts, ends, kind, title, place, photos, cover_id) VALUES (?, ?, ?, ?, ?, ?, ?, ?) "
                "ON CONFLICT(id) DO UPDATE SET starts = excluded.starts, ends = excluded.ends, kind = excluded.kind, "
                "title = excluded.title, place = excluded.place, photos = excluded.photos, cover_id = excluded.cover_id",
                [(e.id, e.starts, e.ends, e.kind, e.title, e.place, e.photos, e.cover_id) for e in events],
            )
            for event_id, photo_ids in members.items():
                self._conn.executemany(
                    "UPDATE photo SET event_id = ? WHERE id = ?", [(event_id or None, int(i)) for i in photo_ids]
                )
            self._conn.executemany("DELETE FROM event WHERE id = ?", [(i,) for i in gone])

    def next_id(self) -> int:
        row = self._conn.execute("SELECT IFNULL(MAX(seq), 0) FROM sqlite_sequence WHERE name = 'event'").fetchone()
        top = self._conn.execute("SELECT IFNULL(MAX(id), 0) FROM event").fetchone()[0]
        return max(int(row[0]) if row else 0, int(top)) + 1

    def rename(self, event_id: int, title: str | None) -> None:
        self._conn.execute("UPDATE event SET own_title = ? WHERE id = ?", (title, event_id))
        self._conn.commit()

    def set_hidden(self, event_id: int, hidden: bool) -> None:
        self._conn.execute("UPDATE event SET hidden = ? WHERE id = ?", (int(hidden), event_id))
        self._conn.commit()

    def keep_together(self, starts: int, ends: int) -> None:
        """The user says everything in this stretch of time is one event."""
        self._conn.execute("INSERT INTO event_span(starts, ends) VALUES (?, ?)", (starts, ends))
        self._conn.commit()

    def spans(self) -> list[tuple[int, int]]:
        return [(r[0], r[1]) for r in self._conn.execute("SELECT starts, ends FROM event_span ORDER BY id")]

    # ---- reading ----

    _COLUMNS = (
        "e.id, e.starts, e.ends, e.kind, e.title, e.own_title, e.place, e.cover_id, e.hidden, "
        "(SELECT COUNT(*) FROM photo p WHERE p.event_id = e.id AND p.status = 'indexed') AS photos"
    )

    @staticmethod
    def _event(r: sqlite3.Row) -> Event:
        return Event(
            id=r["id"], starts=r["starts"], ends=r["ends"], kind=r["kind"], title=r["title"], place=r["place"],
            photos=r["photos"], cover_id=r["cover_id"], own_title=r["own_title"], hidden=bool(r["hidden"]),
        )

    def all(self, hidden: bool = False) -> list[Event]:
        """Newest first."""
        rows = self._conn.execute(
            f"SELECT {self._COLUMNS} FROM event e WHERE e.hidden = ? ORDER BY e.starts DESC", (int(hidden),)
        ).fetchall()
        return [self._event(r) for r in rows if r["photos"]]

    def get(self, event_id: int) -> Event | None:
        row = self._conn.execute(f"SELECT {self._COLUMNS} FROM event e WHERE e.id = ?", (event_id,)).fetchone()
        return self._event(row) if row else None

    def of_photo(self, photo_id: int) -> Event | None:
        row = self._conn.execute("SELECT event_id FROM photo WHERE id = ?", (photo_id,)).fetchone()
        return self.get(row[0]) if row and row[0] else None

    def people_in(self, event_id: int) -> list[tuple[int, str, int]]:
        """(person, name, photos of them in this event), most photos first."""
        rows = self._conn.execute(
            "SELECT q.id, q.name, COUNT(DISTINCT p.id) AS n FROM photo p JOIN face f ON f.photo_id = p.id "
            "JOIN person q ON q.id = f.person_id WHERE p.event_id = ? AND p.status = 'indexed' AND q.name IS NOT NULL "
            "AND q.hidden = 0 GROUP BY q.id ORDER BY n DESC, q.name COLLATE NOCASE",
            (event_id,),
        ).fetchall()
        return [(r["id"], r["name"], r["n"]) for r in rows]
