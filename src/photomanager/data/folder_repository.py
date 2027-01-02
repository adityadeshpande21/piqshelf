from __future__ import annotations

import sqlite3

from photomanager.domain.entities import Folder
from photomanager.search.query_builder import below

# The folder part of a path, with its slash: everything after the last "/" is cut off.
_DIR = "rtrim(p.path, replace(p.path, '/', ''))"
_REL = f"substr({_DIR}, length(rtrim(s.path, '/')) + 2)"


class FolderRepository:
    """The folders inside each source, and how many photos they hold."""

    def __init__(self, conn: sqlite3.Connection) -> None:
        self._conn = conn

    def file_photos(self) -> int:
        """Gives every new or moved photo its folder. Takes seconds for a million photos, and
        nothing at all when there is nothing to do."""
        if not self._conn.execute(
            "SELECT 1 FROM photo WHERE folder_id IS NULL AND source_id IS NOT NULL LIMIT 1"
        ).fetchone():
            return 0
        rows = self._conn.execute(
            f"SELECT DISTINCT p.source_id, {_REL} AS rel FROM photo p JOIN source s ON s.id = p.source_id "
            "WHERE p.folder_id IS NULL"
        ).fetchall()
        wanted: set[tuple[int, str]] = set()
        for r in rows:
            rel = r["rel"]
            while (r["source_id"], rel) not in wanted:
                wanted.add((r["source_id"], rel))
                rel = rel.rstrip("/").rpartition("/")[0]
                rel = f"{rel}/" if rel else ""
        with self._conn:
            self._conn.executemany("INSERT OR IGNORE INTO folder(source_id, rel) VALUES (?, ?)", sorted(wanted))
            return self._conn.execute(
                "UPDATE photo AS p SET folder_id = (SELECT f.id FROM folder f JOIN source s ON s.id = f.source_id "
                f"WHERE f.source_id = p.source_id AND f.rel = {_REL}) "
                "WHERE folder_id IS NULL AND source_id IS NOT NULL"
            ).rowcount

    def counts(self) -> dict[int, dict[str, int]]:
        """{source: {folder: photos directly in it}}, for folders that hold any."""
        found: dict[int, dict[str, int]] = {}
        for r in self._conn.execute(
            "SELECT f.source_id, f.rel, c.n FROM (SELECT folder_id, COUNT(*) AS n FROM photo "
            "WHERE status = 'indexed' AND folder_id IS NOT NULL GROUP BY folder_id) c JOIN folder f ON f.id = c.folder_id"
        ):
            found.setdefault(r["source_id"], {})[r["rel"]] = r["n"]
        return found

    def covers(self, source_id: int, rels: list[str]) -> dict[str, int]:
        """One photo for each folder: the newest in it or below."""
        found: dict[str, int] = {}
        for rel in rels:
            clause, params = below(source_id, rel)
            folders = [r[0] for r in self._conn.execute(f"SELECT id FROM folder f WHERE {clause}", params)]
            best: tuple[int, int] | None = None
            for folder_id in folders[:200]:
                row = self._conn.execute(
                    "SELECT IFNULL(taken_at, 0), id FROM photo WHERE folder_id = ? AND status = 'indexed' "
                    "ORDER BY taken_at DESC LIMIT 1",
                    (folder_id,),
                ).fetchone()
                if row and (best is None or tuple(row) > best):
                    best = (row[0], row[1])
            if best is not None:
                found[rel] = best[1]
        return found


def tree(counts: dict[str, int], source_id: int, rel: str) -> list[Folder]:
    """The folders directly inside `rel`, with everything below them counted."""
    totals: dict[str, int] = {}
    deeper: set[str] = set()
    for path, n in counts.items():
        if path == rel or not path.startswith(rel):
            continue
        child, _, rest = path[len(rel) :].partition("/")
        totals[child] = totals.get(child, 0) + n
        if rest:
            deeper.add(child)
    return [
        Folder(source_id, f"{rel}{name}/", totals[name], name in deeper)
        for name in sorted(totals, key=_natural)
    ]


def _natural(name: str) -> tuple[list[tuple[int, int, str]], str]:
    """2 before 10, whatever the case."""
    parts: list[tuple[int, int, str]] = []
    digits = ""
    for ch in [*name.casefold(), ""]:
        if ch.isdecimal():
            digits += ch
            continue
        if digits:
            parts.append((0, int(digits), ""))
            digits = ""
        parts.append((1, 0, ch))
    return parts, name


def total(counts: dict[str, int], rel: str) -> int:
    return sum(n for path, n in counts.items() if path.startswith(rel))
