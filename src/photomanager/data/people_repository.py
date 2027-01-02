from __future__ import annotations

import sqlite3
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime

import numpy as np
from numpy.typing import NDArray

from photomanager.domain.entities import Photo
from photomanager.domain.faces import MIN_PIXELS, MIN_SCORE, Face, FoundFace, Grouping, Person
from photomanager.search.filters import Page
from photomanager.search.query_builder import here

FACES_VERSION = 1  # bump to have every photo looked at again
_USABLE = f"f.score >= {MIN_SCORE} AND f.px >= {MIN_PIXELS}"


@dataclass
class FaceTable:
    face_ids: NDArray[np.int64]
    photo_ids: NDArray[np.int64]
    person_ids: NDArray[np.int64]  # 0: nobody yet
    turns: NDArray[np.float32]
    vectors: NDArray[np.float32]


def _overlap(a: sqlite3.Row, b: FoundFace) -> float:
    """Shared area of two boxes, as a part of the area they cover together."""
    w = min(a["x"] + a["w"], b.x + b.w) - max(a["x"], b.x)
    h = min(a["y"] + a["h"], b.y + b.h) - max(a["y"], b.y)
    if w <= 0 or h <= 0:
        return 0.0
    return float(w * h / (a["w"] * a["h"] + b.w * b.h - w * h))


class PeopleRepository:
    def __init__(self, conn: sqlite3.Connection) -> None:
        self._conn = conn

    # ---- finding faces ----

    def unseen_count(self) -> int:
        row = self._conn.execute(
            f"SELECT COUNT(*) FROM photo WHERE {here()} AND faces_version < ?", (FACES_VERSION,)
        ).fetchone()
        return int(row[0])

    def unseen(self, after: int, limit: int) -> list[tuple[int, str]]:
        rows = self._conn.execute(
            f"SELECT id, path FROM photo WHERE {here()} AND faces_version < ? AND id > ? "
            "ORDER BY id LIMIT ?",
            (FACES_VERSION, after, limit),
        ).fetchall()
        return [(r["id"], r["path"]) for r in rows]

    def record(self, results: Iterable[tuple[int, list[FoundFace]]]) -> None:
        """Replaces whatever was known about the faces in these photos. A face found again in
        the same place keeps its name and the user's corrections."""
        with self._conn:
            for photo_id, faces in results:
                before = self._conn.execute(
                    "SELECT id, x, y, w, h, person_id, sure FROM face WHERE photo_id = ?", (photo_id,)
                ).fetchall()
                refused = {
                    r["id"]: [n[0] for n in self._conn.execute("SELECT person_id FROM not_person WHERE face_id = ?", (r["id"],))]
                    for r in before
                }
                self._conn.execute("DELETE FROM face WHERE photo_id = ?", (photo_id,))
                for f in faces:
                    face_id = self._conn.execute(
                        "INSERT INTO face(photo_id, x, y, w, h, score, px, turn) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                        (photo_id, f.x, f.y, f.w, f.h, f.score, f.px, f.turn),
                    ).lastrowid
                    self._conn.execute(
                        "INSERT INTO face_vector(face_id, vector) VALUES (?, ?)", (face_id, f.vector)
                    )
                    same = next((r for r in before if _overlap(r, f) > 0.5), None)
                    if same is not None:
                        before.remove(same)
                        self._conn.execute(
                            "UPDATE face SET person_id = ?, sure = ? WHERE id = ?",
                            (same["person_id"], same["sure"], face_id),
                        )
                        self._conn.executemany(
                            "INSERT INTO not_person(face_id, person_id) VALUES (?, ?)",
                            [(face_id, p) for p in refused[same["id"]]],
                        )
                self._conn.execute(
                    "UPDATE photo SET faces_version = ? WHERE id = ?", (FACES_VERSION, photo_id)
                )

    # ---- grouping ----

    def _table(self, where: str, params: Sequence[object] = ()) -> FaceTable:
        ids: list[tuple[int, int, int, float]] = []
        vectors: list[bytes] = []
        for r in self._conn.execute(
            "SELECT f.id, f.photo_id, IFNULL(f.person_id, 0), IFNULL(f.turn, 0), v.vector FROM face f "
            "JOIN face_vector v ON v.face_id = f.id JOIN photo p ON p.id = f.photo_id "
            f"LEFT JOIN person q ON q.id = f.person_id WHERE p.status = 'indexed' AND {where} ORDER BY f.id",
            params,
        ):
            ids.append((r[0], r[1], r[2], r[3]))
            vectors.append(r[4])
        n = len(ids)
        return FaceTable(
            np.fromiter((r[0] for r in ids), np.int64, n),
            np.fromiter((r[1] for r in ids), np.int64, n),
            np.fromiter((r[2] for r in ids), np.int64, n),
            np.fromiter((r[3] for r in ids), np.float32, n),
            np.frombuffer(b"".join(vectors), np.float16).reshape(n, 128).astype(np.float32),
        )

    def newest_face(self) -> int:
        return int(self._conn.execute("SELECT IFNULL(MAX(id), 0) FROM face").fetchone()[0])

    def faces_since(self, face_id: int) -> tuple[int, int]:
        """(faces newer than this one, faces in all)"""
        row = self._conn.execute("SELECT COUNT(*), IFNULL(SUM(id > ?), 0) FROM face", (face_id,)).fetchone()
        return int(row[1]), int(row[0])

    def load_groupable(self, keep_groups: bool = False) -> FaceTable:
        """Faces good enough to compare. Members of unnamed groups count as free, unless
        those groups should stay as they are."""
        table = self._table(f"(({_USABLE}) OR f.person_id IS NOT NULL)")
        if keep_groups:
            return table
        kept = {
            r[0] for r in self._conn.execute("SELECT id FROM person WHERE name IS NOT NULL OR hidden = 1")
        }
        mask = np.isin(table.person_ids, np.fromiter(kept, np.int64, len(kept)))
        table.person_ids = np.where(mask, table.person_ids, 0)
        return table

    def refused(self) -> set[tuple[int, int]]:
        return {(r[0], r[1]) for r in self._conn.execute("SELECT face_id, person_id FROM not_person")}

    def apply_grouping(self, grouping: Grouping, keep_groups: bool = False) -> None:
        now = int(datetime.now(tz=UTC).timestamp())
        with self._conn:
            if not keep_groups:
                self._conn.execute("DELETE FROM person WHERE name IS NULL AND hidden = 0")
            self._conn.executemany(
                # The user may have named or corrected something while this was running.
                "UPDATE face SET person_id = ?1, sure = 0 WHERE id = ?2 AND person_id IS NULL "
                "AND EXISTS(SELECT 1 FROM person WHERE id = ?1) "
                "AND NOT EXISTS(SELECT 1 FROM not_person WHERE face_id = ?2 AND person_id = ?1) "
                "AND NOT EXISTS(SELECT 1 FROM face o WHERE o.person_id = ?1 "
                "AND o.photo_id = (SELECT photo_id FROM face WHERE id = ?2))",
                grouping.known,
            )
            for members in grouping.groups:
                person = self._conn.execute("INSERT INTO person(created_at) VALUES (?)", (now,)).lastrowid
                self._conn.executemany(
                    "UPDATE face SET person_id = ?, sure = 0 WHERE id = ? AND person_id IS NULL",
                    [(person, face) for face in members],
                )

    # ---- reading ----

    def _people(self, where: str, order: str, limit: int = -1, offset: int = 0) -> list[Person]:
        rows = self._conn.execute(
            # SQLite takes f.id from the row that holds the maximum: the clearest face.
            "SELECT q.id, q.name, q.hidden, COUNT(*) AS n, f.id AS cover, "
            "MAX(f.score * MIN(f.px, 160) * (1 - MIN(IFNULL(f.turn, 0), .9))) "
            "FROM person q JOIN face f ON f.person_id = q.id JOIN photo p ON p.id = f.photo_id "
            f"WHERE p.status = 'indexed' AND {where} GROUP BY q.id ORDER BY {order} LIMIT ? OFFSET ?",
            (limit, offset),
        ).fetchall()
        return [Person(r["id"], r["name"], r["n"], r["cover"], bool(r["hidden"])) for r in rows]

    def named(self) -> list[Person]:
        return self._people("q.name IS NOT NULL AND q.hidden = 0", "q.name COLLATE NOCASE")

    def unnamed(self, limit: int, offset: int = 0) -> list[Person]:
        return self._people("q.name IS NULL AND q.hidden = 0", "n DESC, q.id", limit, offset)

    def unnamed_count(self) -> int:
        row = self._conn.execute(
            "SELECT COUNT(*) FROM person q WHERE q.name IS NULL AND q.hidden = 0 AND EXISTS("
            "SELECT 1 FROM face f JOIN photo p ON p.id = f.photo_id "
            "WHERE f.person_id = q.id AND p.status = 'indexed')"
        ).fetchone()
        return int(row[0])

    def hidden(self) -> list[Person]:
        return self._people("q.hidden = 1", "n DESC")

    def get(self, person_id: int) -> Person | None:
        found = self._people(f"q.id = {int(person_id)}", "q.id")
        if found:
            return found[0]
        row = self._conn.execute("SELECT * FROM person WHERE id = ?", (person_id,)).fetchone()
        return Person(row["id"], row["name"], 0, None, bool(row["hidden"])) if row else None

    def sample_faces(self, person_id: int, limit: int = 4) -> list[int]:
        """Clear faces of one person, spread over their photos."""
        rows = self._conn.execute(
            "SELECT f.id FROM face f JOIN photo p ON p.id = f.photo_id "
            "WHERE f.person_id = ? AND p.status = 'indexed' "
            "ORDER BY f.score * MIN(f.px, 160) * (1 - MIN(IFNULL(f.turn, 0), .9)) DESC LIMIT ?",
            (person_id, limit),
        ).fetchall()
        return [r["id"] for r in rows]

    def face(self, face_id: int) -> Face | None:
        row = self._conn.execute(
            "SELECT f.*, q.name AS person_name FROM face f LEFT JOIN person q ON q.id = f.person_id WHERE f.id = ?",
            (face_id,),
        ).fetchone()
        return self._row_to_face(row) if row else None

    def faces_in(self, photo_id: int) -> list[Face]:
        rows = self._conn.execute(
            "SELECT f.*, q.name AS person_name FROM face f LEFT JOIN person q ON q.id = f.person_id "
            "WHERE f.photo_id = ? AND f.score >= 0.7 AND IFNULL(q.hidden, 0) = 0 ORDER BY f.x",
            (photo_id,),
        ).fetchall()
        return [self._row_to_face(r) for r in rows]

    @staticmethod
    def _row_to_face(row: sqlite3.Row) -> Face:
        return Face(
            id=row["id"], photo_id=row["photo_id"], x=row["x"], y=row["y"], w=row["w"], h=row["h"],
            person_id=row["person_id"], sure=bool(row["sure"]), person_name=row["person_name"],
        )

    def face_of(self, person_id: int, photo_id: int) -> int | None:
        row = self._conn.execute(
            "SELECT id FROM face WHERE person_id = ? AND photo_id = ?", (person_id, photo_id)
        ).fetchone()
        return int(row["id"]) if row else None

    def photos_of(self, person_id: int, page: Page) -> list[Photo]:
        from photomanager.data.photo_repository import _row_to_photo

        rows = self._conn.execute(
            f"SELECT * FROM photo WHERE {here()} "
            "AND id IN (SELECT photo_id FROM face WHERE person_id = ?) "
            "ORDER BY taken_at DESC NULLS LAST, id DESC LIMIT ? OFFSET ?",
            (person_id, page.limit, page.offset),
        ).fetchall()
        return [_row_to_photo(r) for r in rows]

    def count_here(self, person_id: int) -> int:
        """A person's photos that can be opened now; the rest is on drives that are away."""
        row = self._conn.execute(
            f"SELECT COUNT(*) FROM photo WHERE {here()} AND id IN (SELECT photo_id FROM face WHERE person_id = ?)",
            (person_id,),
        ).fetchone()
        return int(row[0])

    # ---- what the user says ----

    def find_by_name(self, name: str) -> int | None:
        wanted = name.strip().casefold()
        for r in self._conn.execute("SELECT id, name FROM person WHERE name IS NOT NULL"):
            if r["name"].casefold() == wanted:
                return int(r["id"])
        return None

    def create(self, name: str) -> int:
        cur = self._conn.execute(
            "INSERT INTO person(name, created_at) VALUES (?, ?)",
            (name.strip(), int(datetime.now(tz=UTC).timestamp())),
        )
        self._conn.commit()
        return int(cur.lastrowid or 0)

    def rename(self, person_id: int, name: str | None) -> None:
        self._conn.execute(
            "UPDATE person SET name = ?, hidden = 0 WHERE id = ?", (name.strip() if name else None, person_id)
        )
        self._conn.commit()

    def merge(self, person_id: int, into: int) -> None:
        """Two groups turn out to be the same person. In a photo that has both, the face that
        was already there stays."""
        with self._conn:
            self._conn.execute(
                "UPDATE face SET person_id = NULL, sure = 0 WHERE person_id = ? "
                "AND photo_id IN (SELECT photo_id FROM face WHERE person_id = ?)",
                (person_id, into),
            )
            self._conn.execute("UPDATE face SET person_id = ? WHERE person_id = ?", (into, person_id))
            self._conn.execute(
                "INSERT OR IGNORE INTO not_person(face_id, person_id) "
                "SELECT face_id, ? FROM not_person WHERE person_id = ?",
                (into, person_id),
            )
            self._conn.execute(
                "INSERT OR IGNORE INTO shared_photo(person_id, photo_id, sent_at) "
                "SELECT ?, photo_id, sent_at FROM shared_photo WHERE person_id = ?",
                (into, person_id),
            )
            self._conn.execute("UPDATE person SET hidden = 0 WHERE id = ?", (into,))
            self._conn.execute("DELETE FROM person WHERE id = ?", (person_id,))

    def set_hidden(self, person_id: int, hidden: bool) -> None:
        self._conn.execute("UPDATE person SET hidden = ? WHERE id = ?", (int(hidden), person_id))
        self._conn.commit()

    def set_aside_who_is_nobody(self, tags: Sequence[str]) -> int:
        """Groups of "faces" that are really dogs, or drawings on greeting cards: most of their
        photos have one of these tags. Each group is judged once, so one the user brings back
        stays."""
        marks = ", ".join("?" * len(tags))
        with self._conn:
            found = self._conn.execute(
                "UPDATE person SET hidden = 1 WHERE name IS NULL AND hidden = 0 AND judged = 0 AND id IN ("
                "SELECT f.person_id FROM face f LEFT JOIN (SELECT DISTINCT pt.photo_id FROM photo_tag pt "
                f"JOIN tag t ON t.id = pt.tag_id WHERE t.name IN ({marks})) x ON x.photo_id = f.photo_id "
                "WHERE f.person_id IS NOT NULL GROUP BY f.person_id HAVING COUNT(x.photo_id) > 0.6 * COUNT(*))",
                list(tags),
            ).rowcount
            self._conn.execute("UPDATE person SET judged = 1 WHERE judged = 0")
        return found

    def assign(self, face_id: int, person_id: int) -> None:
        """The user says this face is this person."""
        with self._conn:
            self._conn.execute("DELETE FROM not_person WHERE face_id = ? AND person_id = ?", (face_id, person_id))
            # If the app had put the name on someone else in the same photo, that was wrong.
            self._conn.execute(
                "UPDATE face SET person_id = NULL, sure = 0 WHERE person_id = ? AND id <> ? "
                "AND photo_id = (SELECT photo_id FROM face WHERE id = ?)",
                (person_id, face_id, face_id),
            )
            self._conn.execute("UPDATE face SET person_id = ?, sure = 1 WHERE id = ?", (person_id, face_id))

    def refuse(self, face_id: int, person_id: int) -> None:
        """The user says this face is not this person. The app never suggests it again."""
        with self._conn:
            self._conn.execute(
                "INSERT OR IGNORE INTO not_person(face_id, person_id) VALUES (?, ?)", (face_id, person_id)
            )
            self._conn.execute(
                "UPDATE face SET person_id = NULL, sure = 0 WHERE id = ? AND person_id = ?", (face_id, person_id)
            )

    # ---- questions worth asking ----

    def vectors_of(self, person_id: int, limit: int = 200) -> NDArray[np.float32]:
        rows = self._conn.execute(
            "SELECT v.vector FROM face f JOIN face_vector v ON v.face_id = f.id WHERE f.person_id = ? "
            "ORDER BY f.sure DESC, f.score * f.px DESC LIMIT ?",
            (person_id, limit),
        ).fetchall()
        return np.frombuffer(b"".join(r["vector"] for r in rows), np.float16).reshape(-1, 128).astype(np.float32)

    def candidates(self, person_id: int) -> FaceTable:
        """Good faces that might still be this person: no name yet, not refused, and not in a
        photo this person is already in."""
        return self._table(
            f"{_USABLE} AND (f.person_id IS NULL OR (q.name IS NULL AND q.hidden = 0)) "
            "AND NOT EXISTS(SELECT 1 FROM not_person x WHERE x.face_id = f.id AND x.person_id = ?) "
            "AND f.photo_id NOT IN (SELECT photo_id FROM face WHERE person_id = ?)",
            (person_id, person_id),
        )
