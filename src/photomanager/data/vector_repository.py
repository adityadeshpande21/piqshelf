from __future__ import annotations

import sqlite3
from collections.abc import Iterator, Sequence

import numpy as np
from numpy.typing import NDArray

from photomanager.config.constants import VECTOR_SIZE
from photomanager.search.query_builder import here


class VectorRepository:
    """What each photo shows, as numbers from the picture model (half precision, length 1)."""

    def __init__(self, conn: sqlite3.Connection) -> None:
        self._conn = conn

    def missing_count(self) -> int:
        row = self._conn.execute(
            f"SELECT COUNT(*) FROM photo p WHERE {here('p')} "
            "AND NOT EXISTS (SELECT 1 FROM photo_vector v WHERE v.photo_id = p.id)"
        ).fetchone()
        return int(row[0])

    def missing(self, after: int, limit: int) -> list[tuple[int, str, str | None]]:
        rows = self._conn.execute(
            f"SELECT p.id, p.path, p.thumb_path FROM photo p WHERE {here('p')} AND p.id > ? "
            "AND NOT EXISTS (SELECT 1 FROM photo_vector v WHERE v.photo_id = p.id) ORDER BY p.id LIMIT ?",
            (after, limit),
        ).fetchall()
        return [(r["id"], r["path"], r["thumb_path"]) for r in rows]

    def save(self, photo_ids: Sequence[int], vectors: NDArray[np.float32]) -> None:
        with self._conn:
            self._conn.executemany(
                "INSERT OR REPLACE INTO photo_vector(photo_id, vector) VALUES (?, ?)",
                [(i, v.astype(np.float16).tobytes()) for i, v in zip(photo_ids, vectors, strict=True)],
            )

    def counts(self) -> tuple[int, int]:
        """(photos described, photos in all) among those that can be opened now."""
        total = int(self._conn.execute(f"SELECT COUNT(*) FROM photo WHERE {here()}").fetchone()[0])
        return total - self.missing_count(), total

    def since(self, seq: int, batch: int = 20_000) -> Iterator[tuple[int, NDArray[np.int64], NDArray[np.float16]]]:
        """(last seq, photo ids, vectors) of everything that changed after `seq`, in batches."""
        while True:
            rows = self._conn.execute(
                "SELECT seq, photo_id, vector FROM photo_vector WHERE seq > ? ORDER BY seq LIMIT ?", (seq, batch)
            ).fetchall()
            if not rows:
                return
            seq = rows[-1]["seq"]
            yield (
                seq,
                np.fromiter((r["photo_id"] for r in rows), np.int64, len(rows)),
                np.frombuffer(b"".join(r["vector"] for r in rows), np.float16).reshape(len(rows), VECTOR_SIZE),
            )

    def untagged(self, version: int, after: int, limit: int) -> tuple[NDArray[np.int64], NDArray[np.float16]]:
        """Described photos that haven't been compared with the tags of this version."""
        rows = self._conn.execute(
            "SELECT p.id, v.vector FROM photo p JOIN photo_vector v ON v.photo_id = p.id "
            "WHERE p.tags_version <> ? AND p.id > ? ORDER BY p.id LIMIT ?",
            (version, after, limit),
        ).fetchall()
        return (
            np.fromiter((r["id"] for r in rows), np.int64, len(rows)),
            np.frombuffer(b"".join(r["vector"] for r in rows), np.float16).reshape(len(rows), VECTOR_SIZE),
        )

    def untagged_count(self, version: int) -> int:
        return int(
            self._conn.execute(
                "SELECT COUNT(*) FROM photo p JOIN photo_vector v ON v.photo_id = p.id WHERE p.tags_version <> ?",
                (version,),
            ).fetchone()[0]
        )
