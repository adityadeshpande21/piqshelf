from __future__ import annotations

import json
import sqlite3
from collections.abc import Iterable

from photomanager.domain.entities import Tag
from photomanager.domain.enums import TagSource


class TagRepository:
    def __init__(self, conn: sqlite3.Connection) -> None:
        self._conn = conn

    def _row_to_tag(self, row: sqlite3.Row) -> Tag:
        return Tag(
            id=row["id"],
            name=row["name"],
            name_lower=row["name_lower"],
            other_name=row["other_name"],
            grouping=row["grouping"],
            phrases=tuple(json.loads(row["phrases"])) if row["phrases"] else (),
            looked_for=bool(row["looked_for"]),
            cutoff=row["cutoff"],
            level=row["level"],
        )

    def get_or_create(self, name: str) -> Tag:
        name = " ".join(name.split())
        found = self.find(name)
        if found is not None:
            return found
        self._conn.execute("INSERT INTO tag(name, name_lower) VALUES(?, ?)", (name, name.lower()))
        self._conn.commit()
        found = self.find(name)
        assert found is not None
        return found

    def find(self, name: str) -> Tag | None:
        """By its name, or by its name in Marathi."""
        name = " ".join(name.split()).lower()
        row = self._conn.execute(
            "SELECT * FROM tag WHERE name_lower = ? OR other_name = ? ORDER BY name_lower <> ? LIMIT 1",
            (name, name, name),
        ).fetchone()
        return self._row_to_tag(row) if row else None

    def get(self, tag_id: int) -> Tag | None:
        row = self._conn.execute("SELECT * FROM tag WHERE id = ?", (tag_id,)).fetchone()
        return self._row_to_tag(row) if row else None

    def every(self) -> list[Tag]:
        return [self._row_to_tag(r) for r in self._conn.execute("SELECT * FROM tag ORDER BY name_lower")]

    def tags_for(self, photo_id: int) -> list[Tag]:
        rows = self._conn.execute(
            "SELECT t.* FROM tag t JOIN photo_tag pt ON t.id = pt.tag_id WHERE pt.photo_id = ? "
            "ORDER BY pt.source DESC, t.name_lower",
            (photo_id,),
        ).fetchall()
        return [self._row_to_tag(r) for r in rows]

    def add(self, photo_id: int, tag_id: int, source: TagSource = TagSource.MANUAL) -> None:
        """What the user adds replaces what the app thought."""
        self._conn.execute(
            "INSERT INTO photo_tag(photo_id, tag_id, source) VALUES(?, ?, ?) ON CONFLICT(photo_id, tag_id) "
            "DO UPDATE SET source = excluded.source WHERE excluded.source = 'manual'",
            (photo_id, tag_id, source.value),
        )
        if source == TagSource.MANUAL:
            self._conn.execute("DELETE FROM tag_suppression WHERE photo_id = ? AND tag_id = ?", (photo_id, tag_id))
            self._conn.execute("DELETE FROM tag_maybe WHERE tag_id = ? AND photo_id = ?", (tag_id, photo_id))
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
        """The user says this tag doesn't fit this photo. The app never adds it again."""
        self._conn.execute(
            "INSERT OR IGNORE INTO tag_suppression(photo_id, tag_id) VALUES(?, ?)",
            (photo_id, tag_id),
        )
        self._conn.execute("DELETE FROM tag_maybe WHERE tag_id = ? AND photo_id = ?", (tag_id, photo_id))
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
            SELECT t.*, IFNULL(c.n, 0) AS photo_count FROM tag t
            LEFT JOIN (SELECT pt.tag_id, COUNT(*) AS n FROM photo_tag pt JOIN photo p ON p.id = pt.photo_id
                       WHERE p.status = 'indexed' GROUP BY pt.tag_id) c ON c.tag_id = t.id
            ORDER BY photo_count DESC, t.name_lower
            """
        ).fetchall()
        return [(self._row_to_tag(r), r["photo_count"]) for r in rows]

    def covers(self) -> dict[int, int]:
        """One photo for each tag: the one it fits best."""
        rows = self._conn.execute(
            "SELECT pt.tag_id, pt.photo_id, MAX(IFNULL(pt.score, 2)) FROM photo_tag pt "
            "JOIN photo p ON p.id = pt.photo_id WHERE p.status = 'indexed' AND p.thumb_path > '' GROUP BY pt.tag_id"
        ).fetchall()
        return {r["tag_id"]: r["photo_id"] for r in rows}

    # ---- tags the app adds by itself ----

    def define(
        self,
        name: str,
        phrases: Iterable[str],
        other_name: str | None = None,
        grouping: str | None = None,
        looked_for: bool = True,
        cutoff: float | None = None,
    ) -> Tag:
        """Adds a tag, or says how an existing one is recognised."""
        tag = self.get_or_create(name)
        self._conn.execute(
            "UPDATE tag SET other_name = ?, grouping = ?, phrases = ?, looked_for = ?, cutoff = ? WHERE id = ?",
            (other_name, grouping, json.dumps(list(phrases), ensure_ascii=False), int(looked_for), cutoff, tag.id),
        )
        self._conn.commit()
        found = self.get(tag.id)
        assert found is not None
        return found

    def set_looked_for(self, tag_id: int, on: bool) -> None:
        """Switching a tag off also takes away what the app added, but nothing the user did."""
        with self._conn:
            self._conn.execute("UPDATE tag SET looked_for = ? WHERE id = ?", (int(on), tag_id))
            if not on:
                self._conn.execute("DELETE FROM photo_tag WHERE tag_id = ? AND source = 'auto'", (tag_id,))
                self._conn.execute("DELETE FROM tag_maybe WHERE tag_id = ?", (tag_id,))

    def set_cutoff(self, tag_id: int, cutoff: float | None, level: str | None = None) -> None:
        self._conn.execute("UPDATE tag SET cutoff = ?, level = ? WHERE id = ?", (cutoff, level, tag_id))
        self._conn.commit()

    def rename(self, tag_id: int, name: str) -> None:
        name = " ".join(name.split())
        self._conn.execute("UPDATE tag SET name = ?, name_lower = ? WHERE id = ?", (name, name.lower(), tag_id))
        self._conn.commit()

    def delete(self, tag_id: int) -> None:
        self._conn.execute("DELETE FROM tag WHERE id = ?", (tag_id,))
        self._conn.commit()

    def looked_for(self) -> list[Tag]:
        return [t for t in self.every() if t.looked_for and t.phrases]

    def suppressed(self) -> set[tuple[int, int]]:
        return {(r[0], r[1]) for r in self._conn.execute("SELECT photo_id, tag_id FROM tag_suppression")}

    def store_found(
        self,
        photo_ids: list[int],
        tag_ids: list[int],
        sure: list[tuple[int, int, float]],
        maybe: list[tuple[int, int, float]],
        version: int,
    ) -> None:
        """(photo, tag, certainty) for these photos and tags, in place of what was found before.
        Tags the user added or refused stay as they are."""
        marks = ", ".join("?" * len(tag_ids))
        with self._conn:
            for statement in (
                f"DELETE FROM photo_tag WHERE photo_id = ? AND source = 'auto' AND tag_id IN ({marks})",
                f"DELETE FROM tag_maybe WHERE photo_id = ? AND tag_id IN ({marks})",
            ):
                self._conn.executemany(statement, [(p, *tag_ids) for p in photo_ids])
            self._conn.executemany(
                "INSERT OR IGNORE INTO photo_tag(photo_id, tag_id, source, score) VALUES (?, ?, 'auto', ?)", sure
            )
            self._conn.executemany("INSERT OR IGNORE INTO tag_maybe(photo_id, tag_id, score) VALUES (?, ?, ?)", maybe)
            self._conn.executemany(
                "UPDATE photo SET tags_version = ? WHERE id = ?", [(version, p) for p in photo_ids]
            )

    def forget_answered(self) -> None:
        """No need to ask about a tag the photo has by now."""
        with self._conn:
            self._conn.execute(
                "DELETE FROM tag_maybe WHERE EXISTS (SELECT 1 FROM photo_tag pt "
                "WHERE pt.photo_id = tag_maybe.photo_id AND pt.tag_id = tag_maybe.tag_id)"
            )

    # ---- questions ----

    def maybe_counts(self) -> dict[int, int]:
        rows = self._conn.execute(
            "SELECT m.tag_id, COUNT(*) AS n FROM tag_maybe m JOIN photo p ON p.id = m.photo_id "
            "WHERE p.status = 'indexed' GROUP BY m.tag_id"
        ).fetchall()
        return {r["tag_id"]: r["n"] for r in rows}

    def maybe(self, tag_id: int, limit: int) -> list[int]:
        """Photos this tag might fit, likeliest first."""
        rows = self._conn.execute(
            "SELECT m.photo_id FROM tag_maybe m JOIN photo p ON p.id = m.photo_id "
            "WHERE m.tag_id = ? AND p.status = 'indexed' ORDER BY m.score DESC LIMIT ?",
            (tag_id, limit),
        ).fetchall()
        return [r["photo_id"] for r in rows]
