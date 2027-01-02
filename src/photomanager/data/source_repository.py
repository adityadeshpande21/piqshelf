from __future__ import annotations

import sqlite3
from datetime import UTC, datetime
from pathlib import Path

from photomanager.domain.entities import Source

COLORS = 8  # the pastels that tell folders apart


def _row_to_source(row: sqlite3.Row) -> Source:
    return Source(
        id=row["id"],
        path=Path(row["path"]),
        label=row["label"],
        volume_id=row["volume_id"],
        inside=row["inside"],
        connected=bool(row["connected"]),
        unfinished=bool(row["unfinished"]),
        thumbs_on_mac=bool(row["thumbs_on_mac"]),
        color=row["color"] or 0,
        auto_check=bool(row["auto_check"]),
    )


class SourceRepository:
    """The photo folders in the library, on any number of drives."""

    def __init__(self, conn: sqlite3.Connection) -> None:
        self._conn = conn

    def all(self) -> list[Source]:
        rows = self._conn.execute("SELECT * FROM source ORDER BY label COLLATE NOCASE, id").fetchall()
        return [_row_to_source(r) for r in rows]

    def get(self, source_id: int) -> Source | None:
        row = self._conn.execute("SELECT * FROM source WHERE id = ?", (source_id,)).fetchone()
        return _row_to_source(row) if row else None

    def add(
        self,
        path: Path,
        label: str,
        volume_id: str | None = None,
        inside: str | None = None,
        connected: bool = True,
        thumbs_on_mac: bool = False,
    ) -> Source:
        """`unfinished` starts out true: the folder has yet to be scanned."""
        used = [s.color for s in self.all()]
        color = min(range(COLORS), key=lambda c: (used.count(c), c))
        cur = self._conn.execute(
            "INSERT INTO source(path, label, volume_id, inside, connected, unfinished, thumbs_on_mac, added_at, color) "
            "VALUES (?, ?, ?, ?, ?, 1, ?, ?, ?)",
            (
                str(path), label, volume_id, inside, int(connected), int(thumbs_on_mac),
                int(datetime.now(tz=UTC).timestamp()), color,
            ),
        )
        self._conn.commit()
        found = self.get(int(cur.lastrowid or 0))
        assert found is not None
        return found

    def set_connected(self, source_id: int, connected: bool) -> None:
        self._conn.execute("UPDATE source SET connected = ? WHERE id = ?", (int(connected), source_id))
        self._conn.commit()

    def set_unfinished(self, source_id: int, unfinished: bool) -> None:
        self._conn.execute("UPDATE source SET unfinished = ? WHERE id = ?", (int(unfinished), source_id))
        self._conn.commit()

    def set_auto_check(self, source_id: int, on: bool) -> None:
        self._conn.execute("UPDATE source SET auto_check = ? WHERE id = ?", (int(on), source_id))
        self._conn.commit()

    def rename(self, source_id: int, label: str) -> None:
        """Changes the name shown in the app, never the folder."""
        self._conn.execute("UPDATE source SET label = ? WHERE id = ?", (label, source_id))
        self._conn.commit()

    def set_volume(self, source_id: int, volume_id: str | None, inside: str | None) -> None:
        self._conn.execute(
            "UPDATE source SET volume_id = ?, inside = ? WHERE id = ?", (volume_id, inside, source_id)
        )
        self._conn.commit()

    def relocate(self, source: Source, path: Path) -> None:
        """The same folder is now at another path, for example because the drive was renamed."""
        old, new = str(source.path), str(path)
        prefix, start = old.rstrip("/") + "/", len(old.rstrip("/")) + 1
        with self._conn:
            for table, column in (("photo", "path"), ("photo", "thumb_path"), ("photo_copy", "path")):
                self._conn.execute(
                    f"UPDATE {table} SET {column} = ? || substr({column}, ?) "
                    f"WHERE source_id = ? AND substr({column}, 1, ?) = ?",
                    (new.rstrip("/"), start, source.id, len(prefix), prefix),
                )
            self._conn.execute("UPDATE source SET path = ? WHERE id = ?", (new, source.id))

    def photo_counts(self) -> dict[int, int]:
        rows = self._conn.execute(
            "SELECT source_id, COUNT(*) AS n FROM photo WHERE status = 'indexed' GROUP BY source_id"
        ).fetchall()
        return {r["source_id"]: r["n"] for r in rows if r["source_id"] is not None}

    def _switch_to_copies(self, photos: str, params: tuple[object, ...], connected: bool) -> int:
        """Lets an exact copy in another folder stand in for each of these photos. The photo
        keeps its id, and so its people, tags and albums."""
        rows = self._conn.execute(
            "SELECT p.id, p.path, p.source_id, p.mtime, p.filesize, c.path AS c_path, c.source_id AS c_source, "
            "c.mtime AS c_mtime, c.filesize AS c_size FROM photo p JOIN photo_copy c ON c.photo_id = p.id "
            f"JOIN source s ON s.id = c.source_id WHERE s.connected = ? AND {photos} GROUP BY p.id",
            (int(connected), *params),
        ).fetchall()
        self._conn.executemany("DELETE FROM photo_copy WHERE path = ?", [(r["c_path"],) for r in rows])
        self._conn.executemany(
            "INSERT OR REPLACE INTO photo_copy(path, photo_id, source_id, mtime, filesize) VALUES (?, ?, ?, ?, ?)",
            [(r["path"], r["id"], r["source_id"], r["mtime"], r["filesize"]) for r in rows],
        )
        self._conn.executemany(
            # No thumbnail yet on that drive: the next sync makes one.
            "UPDATE photo SET path = ?, filename = ?, source_id = ?, mtime = ?, filesize = ?, thumb_path = NULL "
            "WHERE id = ?",
            [
                (r["c_path"], Path(r["c_path"]).name, r["c_source"], r["c_mtime"], r["c_size"], r["id"])
                for r in rows
            ],
        )
        for source_id in {r["c_source"] for r in rows}:
            self._conn.execute("UPDATE source SET unfinished = 1 WHERE id = ?", (source_id,))
        return len(rows)

    def use_connected_copies(self) -> int:
        """Photos whose drive is away, but that also exist on a drive that is here."""
        with self._conn:
            return self._switch_to_copies(
                "p.source_id IN (SELECT id FROM source WHERE connected = 0)", (), connected=True
            )

    def remove(self, source_id: int) -> None:
        """Forgets a folder and its photos. Photos that also exist in another folder stay, with
        everything known about them. Files are never touched."""
        with self._conn:
            self._conn.execute("DELETE FROM photo_copy WHERE source_id = ?", (source_id,))
            for connected in (True, False):
                self._switch_to_copies("p.source_id = ?", (source_id,), connected)
            self._conn.execute("DELETE FROM photo_copy WHERE source_id = ?", (source_id,))
            self._conn.execute(
                "DELETE FROM placement WHERE photo_id IN (SELECT id FROM photo WHERE source_id = ?)", (source_id,)
            )
            self._conn.execute("DELETE FROM photo WHERE source_id = ?", (source_id,))
            self._conn.execute("DELETE FROM source WHERE id = ?", (source_id,))
