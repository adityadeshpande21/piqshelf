"""Finds the photos that fit a description best.

What each photo shows is kept in the library. For searching, the same numbers are also laid out
one after another in a file, which a Mac reads far faster than a million database rows and
without keeping them all in memory.
"""

from __future__ import annotations

import threading
from pathlib import Path

import numpy as np
from numpy.typing import NDArray

from photomanager.config.constants import VECTOR_SIZE
from photomanager.data.vector_repository import VectorRepository

_ROWS = 50_000


class PictureIndex:
    def __init__(self, folder: Path) -> None:
        self._vectors, self._rows = folder / "search.f16", folder / "search.rows"
        self._lock = threading.Lock()

    def _known(self) -> NDArray[np.int64]:
        """(seq, photo id) of every row in the file. Rows are written before they are claimed, so
        a crash leaves nothing worse than unclaimed rows at the end."""
        try:
            rows = np.fromfile(self._rows, np.int64)
            rows = rows[: len(rows) // 2 * 2].reshape(-1, 2)
            if self._vectors.stat().st_size >= len(rows) * VECTOR_SIZE * 2:
                return rows
        except OSError:
            pass
        return np.empty((0, 2), np.int64)

    def update(self, repo: VectorRepository) -> NDArray[np.int64]:
        """Adds what changed since last time."""
        with self._lock:
            rows = self._known()
            last = int(rows[-1, 0]) if len(rows) else 0
            newest = repo._conn.execute("SELECT IFNULL(MAX(seq), 0) FROM photo_vector").fetchone()[0]
            if newest == last:
                return rows
            if newest < last:  # another library
                rows, last = np.empty((0, 2), np.int64), 0
            self._vectors.parent.mkdir(parents=True, exist_ok=True)
            with self._vectors.open("r+b" if len(rows) else "w+b") as out:
                out.truncate(len(rows) * VECTOR_SIZE * 2)
                out.seek(0, 2)
                for seq, ids, vectors in repo.since(last):
                    out.write(vectors.tobytes())
                    claimed = np.stack([np.full(len(ids), seq), ids], axis=1)
                    rows = np.concatenate([rows, claimed])
            rows.tofile(self._rows)
            return rows

    def search(
        self, wanted: NDArray[np.float32], repo: VectorRepository, top: int = 300, among: NDArray[np.int64] | None = None
    ) -> tuple[list[int], NDArray[np.float32]]:
        """(photo ids, likeness), best first. `among`: only these photos."""
        rows = self.update(repo)
        if not len(rows):
            return [], np.empty(0, np.float32)
        data = np.memmap(self._vectors, np.float16, "r", shape=(len(rows), VECTOR_SIZE))
        scores = np.empty(len(rows), np.float32)
        for start in range(0, len(rows), _ROWS):
            scores[start : start + _ROWS] = data[start : start + _ROWS].astype(np.float32) @ wanted
        ids = rows[:, 1]
        # A photo that changed has several rows: only its last one counts.
        _, last = np.unique(ids[::-1], return_index=True)
        keep = np.zeros(len(rows), bool)
        keep[len(rows) - 1 - last] = True
        if among is not None:
            keep &= np.isin(ids, among)
        scores[~keep] = -np.inf
        top = min(top, int(keep.sum()))
        if not top:
            return [], np.empty(0, np.float32)
        best = np.argpartition(-scores, top - 1)[:top]
        best = best[np.argsort(-scores[best])]
        return [int(i) for i in ids[best]], scores[best]
