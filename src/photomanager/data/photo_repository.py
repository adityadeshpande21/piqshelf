from __future__ import annotations

import sqlite3
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path

from photomanager.config.constants import META_VERSION
from photomanager.domain.entities import Photo
from photomanager.domain.enums import PhotoStatus
from photomanager.search.filters import FilterSet, Page
from photomanager.search.query_builder import here

__all__ = ["FilterSet", "Page", "PhotoRepository"]


def _row_to_photo(row: sqlite3.Row) -> Photo:
    return Photo(
        id=row["id"],
        content_hash=row["content_hash"],
        path=Path(row["path"]),
        filename=row["filename"],
        mtime=row["mtime"],
        filesize=row["filesize"],
        status=PhotoStatus(row["status"]),
        taken_at=datetime.fromtimestamp(row["taken_at"], tz=UTC)
        if row["taken_at"] is not None
        else None,
        latitude=row["latitude"],
        longitude=row["longitude"],
        place=row["place"],
        camera=row["camera"],
        width=row["width"],
        height=row["height"],
        meta_version=row["meta_version"],
        source_id=row["source_id"],
        thumb_path=row["thumb_path"],
        favorite=bool(row["favorite"]),
        indexed_at=datetime.fromtimestamp(row["indexed_at"], tz=UTC)
        if row["indexed_at"] is not None
        else None,
        embedding=row["embedding"],
    )


class PhotoRepository:
    def __init__(self, conn: sqlite3.Connection) -> None:
        self._conn = conn

    def get(self, photo_id: int) -> Photo | None:
        row = self._conn.execute(
            "SELECT * FROM photo WHERE id = ?", (photo_id,)
        ).fetchone()
        return _row_to_photo(row) if row else None

    def by_hash(self, content_hash: str) -> Photo | None:
        row = self._conn.execute(
            "SELECT * FROM photo WHERE content_hash = ?", (content_hash,)
        ).fetchone()
        return _row_to_photo(row) if row else None

    def by_path(self, path: Path) -> Photo | None:
        row = self._conn.execute(
            "SELECT * FROM photo WHERE path = ?", (str(path),)
        ).fetchone()
        return _row_to_photo(row) if row else None

    def query(self, filters: FilterSet, page: Page) -> list[Photo]:
        where, params = filters.where_clause()
        rows = self._conn.execute(
            f"SELECT * FROM photo WHERE {where} ORDER BY taken_at DESC NULLS LAST LIMIT ? OFFSET ?",
            [*params, page.limit, page.offset],
        ).fetchall()
        return [_row_to_photo(r) for r in rows]

    def count(self, filters: FilterSet) -> int:
        where, params = filters.where_clause()
        row = self._conn.execute(
            f"SELECT COUNT(*) FROM photo WHERE {where}", params
        ).fetchone()
        return int(row[0])

    def upsert(self, photo: Photo) -> int:
        taken_ts = (
            int(photo.taken_at.timestamp()) if photo.taken_at is not None else None
        )
        indexed_ts = (
            int(photo.indexed_at.timestamp()) if photo.indexed_at is not None else None
        )
        cur = self._conn.execute(
            """
            INSERT INTO photo (
                content_hash, path, filename, mtime, filesize,
                taken_at, latitude, longitude, place, camera,
                width, height, thumb_path, favorite, status, indexed_at, embedding, meta_version, source_id
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(content_hash) DO UPDATE SET
                path=excluded.path,
                filename=excluded.filename,
                mtime=excluded.mtime,
                filesize=excluded.filesize,
                taken_at=excluded.taken_at,
                latitude=excluded.latitude,
                longitude=excluded.longitude,
                place=excluded.place,
                camera=excluded.camera,
                width=excluded.width,
                height=excluded.height,
                thumb_path=excluded.thumb_path,
                favorite=MAX(photo.favorite, excluded.favorite),
                status=excluded.status,
                indexed_at=excluded.indexed_at,
                embedding=excluded.embedding,
                meta_version=excluded.meta_version,
                source_id=excluded.source_id
            """,
            (
                photo.content_hash,
                str(photo.path),
                photo.filename,
                photo.mtime,
                photo.filesize,
                taken_ts,
                photo.latitude,
                photo.longitude,
                photo.place,
                photo.camera,
                photo.width,
                photo.height,
                photo.thumb_path,
                1 if photo.favorite else 0,
                photo.status.value,
                indexed_ts,
                photo.embedding,
                photo.meta_version,
                photo.source_id,
            ),
        )
        self._conn.commit()
        return cur.lastrowid or self._conn.execute(
            "SELECT id FROM photo WHERE content_hash = ?", (photo.content_hash,)
        ).fetchone()["id"]

    def update_path(
        self,
        photo_id: int,
        path: Path,
        mtime: int | None = None,
        filesize: int | None = None,
        source_id: int | None = None,
    ) -> None:
        """The same photo is now at another path. A photo that had gone missing is back."""
        self._conn.execute(
            "UPDATE photo SET path = ?, filename = ?, mtime = COALESCE(?, mtime), "
            "filesize = COALESCE(?, filesize), source_id = COALESCE(?, source_id), "
            "status = CASE WHEN status = 'missing' THEN 'indexed' ELSE status END WHERE id = ?",
            (str(path), path.name, mtime, filesize, source_id, photo_id),
        )
        self._conn.execute("DELETE FROM photo_copy WHERE path = ?", (str(path),))
        self._conn.commit()

    def rewrite(self, photo_id: int, photo: Photo) -> None:
        """Replaces everything read from the file, and nothing the user added: the photo
        keeps its id, and so its tags, albums, favorite and prints. The search embedding
        is dropped, and faces are looked for again, only if the contents changed."""
        self._conn.execute(
            """
            UPDATE photo SET
                embedding = CASE WHEN content_hash = ? THEN embedding ELSE NULL END,
                faces_version = CASE WHEN content_hash = ? THEN faces_version ELSE 0 END,
                content_hash = ?, path = ?, filename = ?, mtime = ?, filesize = ?,
                taken_at = ?, latitude = ?, longitude = ?, place = ?, camera = ?,
                width = ?, height = ?, thumb_path = ?, status = ?, indexed_at = ?, meta_version = ?,
                source_id = ?
            WHERE id = ?
            """,
            (
                photo.content_hash, photo.content_hash, photo.content_hash,
                str(photo.path), photo.filename,
                photo.mtime, photo.filesize,
                int(photo.taken_at.timestamp()) if photo.taken_at is not None else None,
                photo.latitude, photo.longitude, photo.place, photo.camera,
                photo.width, photo.height, photo.thumb_path, photo.status.value,
                int(photo.indexed_at.timestamp()) if photo.indexed_at is not None else None,
                photo.meta_version, photo.source_id, photo_id,
            ),
        )
        self._conn.commit()

    def outdated_count(self) -> int:
        """Photos read by an older version of the app (see META_VERSION)."""
        row = self._conn.execute(
            f"SELECT COUNT(*) FROM photo WHERE {here()} AND meta_version < ?",
            (META_VERSION,),
        ).fetchone()
        return int(row[0])

    # ---- exact copies of a photo ----

    def add_copy(
        self, photo_id: int, path: Path, mtime: int, filesize: int, source_id: int | None = None
    ) -> None:
        self._conn.execute(
            "INSERT OR REPLACE INTO photo_copy(path, photo_id, mtime, filesize, source_id) VALUES (?, ?, ?, ?, ?)",
            (str(path), photo_id, mtime, filesize, source_id),
        )
        self._conn.commit()

    def copy_at(self, path: Path) -> tuple[int, int, int] | None:
        """(photo_id, mtime, filesize) if this path is a known extra copy."""
        row = self._conn.execute(
            "SELECT photo_id, mtime, filesize FROM photo_copy WHERE path = ?", (str(path),)
        ).fetchone()
        return (row["photo_id"], row["mtime"], row["filesize"]) if row else None

    def copies_of(self, photo_id: int) -> list[tuple[Path, int | None]]:
        """(path, source_id) of every other file with the same contents, connected drives first."""
        rows = self._conn.execute(
            "SELECT c.path, c.source_id FROM photo_copy c LEFT JOIN source s ON s.id = c.source_id "
            "WHERE c.photo_id = ? ORDER BY IFNULL(s.connected, 1) DESC, c.path",
            (photo_id,),
        ).fetchall()
        return [(Path(r["path"]), r["source_id"]) for r in rows]

    def copy_paths(self, source_id: int | None) -> list[str]:
        return [
            r["path"]
            for r in self._conn.execute("SELECT path FROM photo_copy WHERE source_id IS ?", (source_id,))
        ]

    def remove_copy(self, path: str) -> None:
        self._conn.execute("DELETE FROM photo_copy WHERE path = ?", (path,))
        self._conn.commit()

    def is_away(self, source_id: int | None) -> bool:
        """True while the drive this photo is on isn't connected."""
        row = self._conn.execute("SELECT connected FROM source WHERE id = ?", (source_id,)).fetchone()
        return row is not None and not row["connected"]

    def set_status(self, photo_id: int, status: PhotoStatus) -> None:
        self._conn.execute(
            "UPDATE photo SET status = ? WHERE id = ?", (status.value, photo_id)
        )
        self._conn.commit()

    def set_thumb_path(self, photo_id: int, thumb_path: str) -> None:
        self._conn.execute(
            "UPDATE photo SET thumb_path = ? WHERE id = ?", (thumb_path, photo_id)
        )
        self._conn.commit()

    def set_favorite(self, photo_id: int, value: bool) -> None:
        self._conn.execute(
            "UPDATE photo SET favorite = ? WHERE id = ?", (1 if value else 0, photo_id)
        )
        self._conn.commit()

    def indexed_paths(self, source_id: int | None) -> list[str]:
        rows = self._conn.execute(
            "SELECT path FROM photo WHERE status = 'indexed' AND source_id IS ?", (source_id,)
        ).fetchall()
        return [r["path"] for r in rows]

    def duplicates(self) -> list[list[Photo]]:
        """Files with identical contents, one list per photo, the indexed file first."""
        rows = self._conn.execute(
            "SELECT * FROM photo WHERE status = 'indexed' "
            "AND id IN (SELECT photo_id FROM photo_copy) ORDER BY path"
        ).fetchall()
        result: list[list[Photo]] = []
        for row in rows:
            photo = _row_to_photo(row)
            copies = [replace(photo, path=p, filename=p.name) for p, _ in self.copies_of(photo.id)]
            result.append([photo, *copies])
        return result

    def list_by_month(self, page: Page) -> list[tuple[str, list[Photo]]]:
        rows = self._conn.execute(
            """
            SELECT * FROM photo
            WHERE status = 'indexed'
            ORDER BY taken_at DESC NULLS LAST
            LIMIT ? OFFSET ?
            """,
            (page.limit, page.offset),
        ).fetchall()
        groups: dict[str, list[Photo]] = {}
        order: list[str] = []
        for row in rows:
            photo = _row_to_photo(row)
            key = photo.taken_at.strftime("%B %Y") if photo.taken_at else "Unknown Date"
            if key not in groups:
                groups[key] = []
                order.append(key)
            groups[key].append(photo)
        return [(k, groups[k]) for k in order]

    def embedding_counts(self) -> tuple[int, int]:
        """Returns (embedded, total) over indexed photos. COUNT(embedding) counts non-NULL."""
        row = self._conn.execute(
            f"SELECT COUNT(embedding), COUNT(*) FROM photo WHERE {here()}"
        ).fetchone()
        return int(row[0]), int(row[1])

    def get_app_state(self, key: str) -> str | None:
        row = self._conn.execute(
            "SELECT value FROM app_state WHERE key = ?", (key,)
        ).fetchone()
        return row["value"] if row else None

    def set_app_state(self, key: str, value: str) -> None:
        self._conn.execute(
            "INSERT INTO app_state(key, value) VALUES(?, ?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
            (key, value),
        )
        self._conn.commit()
