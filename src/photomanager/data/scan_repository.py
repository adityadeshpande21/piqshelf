from __future__ import annotations

import sqlite3
import time
from datetime import datetime
from pathlib import Path

from photomanager.domain.entities import ScanProblem, ScanRun

_KEPT = 200


def _when(stamp: int | None) -> datetime | None:
    return datetime.fromtimestamp(stamp) if stamp is not None else None


class ScanRepository:
    """What each scan found, and the files that couldn't be read."""

    def __init__(self, conn: sqlite3.Connection) -> None:
        self._conn = conn

    def start(self, source_id: int, rel: str) -> int:
        with self._conn:
            self._conn.execute("UPDATE scan_run SET state = 'stopped' WHERE state = 'running'")
            cur = self._conn.execute(
                "INSERT INTO scan_run(source_id, rel, started_at) VALUES (?, ?, ?)",
                (source_id, rel, int(time.time())),
            )
            self._conn.execute(
                "DELETE FROM scan_run WHERE id <= ? - ? AND id NOT IN "
                "(SELECT MAX(id) FROM scan_run WHERE state = 'done' AND rel = '' GROUP BY source_id)",
                (cur.lastrowid, _KEPT),
            )
        return int(cur.lastrowid or 0)

    def finish(self, run_id: int, state: str, added: int, changed: int, missing: int, failed: int) -> None:
        with self._conn:
            self._conn.execute(
                "UPDATE scan_run SET finished_at = ?, state = ?, added = ?, changed = ?, missing = ?, failed = ? "
                "WHERE id = ?",
                (int(time.time()), state, added, changed, missing, failed, run_id),
            )

    @staticmethod
    def _run(r: sqlite3.Row) -> ScanRun:
        started = _when(r["started_at"])
        assert started is not None
        return ScanRun(
            r["source_id"], r["rel"], started, _when(r["finished_at"]), r["state"],
            r["added"], r["changed"], r["missing"], r["failed"],
        )

    def recent(self, limit: int = 20) -> list[ScanRun]:
        return [
            self._run(r)
            for r in self._conn.execute(
                "SELECT * FROM scan_run WHERE finished_at IS NOT NULL ORDER BY id DESC LIMIT ?", (limit,)
            )
        ]

    def last(self, source_id: int, rel: str = "") -> ScanRun | None:
        """The last finished scan that covered this folder."""
        row = self._conn.execute(
            "SELECT * FROM scan_run WHERE source_id = ? AND state = 'done' AND substr(?, 1, length(rel)) = rel "
            "ORDER BY id DESC LIMIT 1",
            (source_id, rel),
        ).fetchone()
        return self._run(row) if row else None

    # ---- files that couldn't be read ----

    def report(self, path: Path, source_id: int | None, reason: str) -> None:
        with self._conn:
            self._conn.execute(
                "INSERT OR REPLACE INTO scan_problem(path, source_id, reason, found_at) VALUES (?, ?, ?, ?)",
                (str(path), source_id, reason, int(time.time())),
            )

    def solved(self, paths: list[str]) -> None:
        with self._conn:
            self._conn.executemany("DELETE FROM scan_problem WHERE path = ?", [(p,) for p in paths])

    def problem_paths(self, source_id: int | None) -> set[str]:
        return {
            r[0] for r in self._conn.execute("SELECT path FROM scan_problem WHERE source_id IS ?", (source_id,))
        }

    def problems(self, source_id: int, folder: str, limit: int = 500) -> list[ScanProblem]:
        """`folder` is a full path that ends with a slash."""
        rows = self._conn.execute(
            "SELECT * FROM scan_problem WHERE source_id = ? AND path >= ? AND path < ? ORDER BY path LIMIT ?",
            (source_id, folder, folder[:-1] + "0", limit),
        ).fetchall()
        return [ScanProblem(Path(r["path"]), r["source_id"], r["reason"]) for r in rows]

    def problem_count(self, source_id: int, folder: str) -> int:
        return int(
            self._conn.execute(
                "SELECT COUNT(*) FROM scan_problem WHERE source_id = ? AND path >= ? AND path < ?",
                (source_id, folder, folder[:-1] + "0"),
            ).fetchone()[0]
        )
