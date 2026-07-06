from __future__ import annotations

import sqlite3
from datetime import UTC, datetime

from photomanager.domain.entities import Placement, PrintAlbum, PrintPage
from photomanager.domain.enums import FitMode


def _row_to_print_album(row: sqlite3.Row) -> PrintAlbum:
    return PrintAlbum(
        id=row["id"],
        name=row["name"],
        source_album_id=row["source_album_id"],
        paper_size=row["paper_size"],
        cut_guides=bool(row["cut_guides"]),
        border_width_mm=row["border_width_mm"],
        border_color=row["border_color"],
        created_at=datetime.fromtimestamp(row["created_at"], tz=UTC),
        updated_at=datetime.fromtimestamp(row["updated_at"], tz=UTC),
        render_fingerprint=row["render_fingerprint"],
        last_viewed_page=row["last_viewed_page"],
    )


def _row_to_print_page(row: sqlite3.Row) -> PrintPage:
    return PrintPage(
        id=row["id"],
        print_album_id=row["print_album_id"],
        position=row["position"],
        template_id=row["template_id"],
    )


def _row_to_placement(row: sqlite3.Row) -> Placement:
    return Placement(
        id=row["id"],
        page_id=row["page_id"],
        slot_index=row["slot_index"],
        photo_id=row["photo_id"],
        fit_mode=FitMode(row["fit_mode"]),
        rotation=row["rotation"],
        pan_x=row["pan_x"],
        pan_y=row["pan_y"],
        zoom=row["zoom"],
    )


class PrintAlbumRepository:
    def __init__(self, conn: sqlite3.Connection) -> None:
        self._conn = conn

    def _touch(self, print_album_id: int) -> None:
        now_ts = int(datetime.now(tz=UTC).timestamp())
        self._conn.execute(
            "UPDATE print_album SET updated_at = ? WHERE id = ?", (now_ts, print_album_id)
        )

    def create(self, name: str, source_album_id: int | None, paper_size: str) -> PrintAlbum:
        now_ts = int(datetime.now(tz=UTC).timestamp())
        cur = self._conn.execute(
            """
            INSERT INTO print_album(name, source_album_id, paper_size, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            (name, source_album_id, paper_size, now_ts, now_ts),
        )
        self._conn.commit()
        row = self._conn.execute(
            "SELECT * FROM print_album WHERE id = ?", (cur.lastrowid,)
        ).fetchone()
        return _row_to_print_album(row)

    def get(self, print_album_id: int) -> PrintAlbum | None:
        row = self._conn.execute(
            "SELECT * FROM print_album WHERE id = ?", (print_album_id,)
        ).fetchone()
        return _row_to_print_album(row) if row else None

    def rename(self, print_album_id: int, name: str) -> None:
        self._conn.execute(
            "UPDATE print_album SET name = ? WHERE id = ?", (name, print_album_id)
        )
        self._touch(print_album_id)
        self._conn.commit()

    def delete(self, print_album_id: int) -> None:
        # CASCADE deletes print_page + placement rows; photo/album rows are never touched
        self._conn.execute("DELETE FROM print_album WHERE id = ?", (print_album_id,))
        self._conn.commit()

    def list_all(self) -> list[tuple[PrintAlbum, int]]:
        rows = self._conn.execute(
            """
            SELECT pa.*, COUNT(pp.id) AS page_count
            FROM print_album pa
            LEFT JOIN print_page pp ON pa.id = pp.print_album_id
            GROUP BY pa.id
            ORDER BY pa.updated_at DESC
            """
        ).fetchall()
        return [(_row_to_print_album(r), r["page_count"]) for r in rows]

    def set_render_fingerprint(self, print_album_id: int, fingerprint: str | None) -> None:
        self._conn.execute(
            "UPDATE print_album SET render_fingerprint = ? WHERE id = ?",
            (fingerprint, print_album_id),
        )
        self._conn.commit()

    def set_last_viewed_page(self, print_album_id: int, page_id: int) -> None:
        self._conn.execute(
            "UPDATE print_album SET last_viewed_page = ? WHERE id = ?",
            (page_id, print_album_id),
        )
        self._conn.commit()

    def set_border(self, print_album_id: int, border_width_mm: float, border_color: str) -> None:
        self._conn.execute(
            "UPDATE print_album SET border_width_mm = ?, border_color = ? WHERE id = ?",
            (border_width_mm, border_color, print_album_id),
        )
        self._touch(print_album_id)
        self._conn.commit()

    # -- pages ---------------------------------------------------------

    def add_page(self, print_album_id: int, template_id: str) -> PrintPage:
        row = self._conn.execute(
            "SELECT COALESCE(MAX(position), -1) + 1 AS next_pos FROM print_page "
            "WHERE print_album_id = ?",
            (print_album_id,),
        ).fetchone()
        position = row["next_pos"]
        cur = self._conn.execute(
            "INSERT INTO print_page(print_album_id, position, template_id) VALUES (?, ?, ?)",
            (print_album_id, position, template_id),
        )
        self._touch(print_album_id)
        self._conn.commit()
        page_row = self._conn.execute(
            "SELECT * FROM print_page WHERE id = ?", (cur.lastrowid,)
        ).fetchone()
        return _row_to_print_page(page_row)

    def get_page(self, page_id: int) -> PrintPage | None:
        row = self._conn.execute(
            "SELECT * FROM print_page WHERE id = ?", (page_id,)
        ).fetchone()
        return _row_to_print_page(row) if row else None

    def pages_for(self, print_album_id: int) -> list[PrintPage]:
        rows = self._conn.execute(
            "SELECT * FROM print_page WHERE print_album_id = ? ORDER BY position",
            (print_album_id,),
        ).fetchall()
        return [_row_to_print_page(r) for r in rows]

    def delete_page(self, page_id: int) -> None:
        page = self.get_page(page_id)
        self._conn.execute("DELETE FROM print_page WHERE id = ?", (page_id,))
        if page is not None:
            self._touch(page.print_album_id)
        self._conn.commit()

    def set_page_template(self, page_id: int, template_id: str) -> None:
        page = self.get_page(page_id)
        self._conn.execute(
            "UPDATE print_page SET template_id = ? WHERE id = ?", (template_id, page_id)
        )
        if page is not None:
            self._touch(page.print_album_id)
        self._conn.commit()

    def reorder_pages(self, print_album_id: int, ordered_page_ids: list[int]) -> None:
        for position, page_id in enumerate(ordered_page_ids):
            self._conn.execute(
                "UPDATE print_page SET position = ? WHERE id = ? AND print_album_id = ?",
                (position, page_id, print_album_id),
            )
        self._touch(print_album_id)
        self._conn.commit()

    # -- placements ------------------------------------------------------

    def placements_for(self, page_id: int) -> list[Placement]:
        rows = self._conn.execute(
            "SELECT * FROM placement WHERE page_id = ? ORDER BY slot_index",
            (page_id,),
        ).fetchall()
        return [_row_to_placement(r) for r in rows]

    def add_placement(self, page_id: int, slot_index: int, photo_id: int) -> Placement:
        cur = self._conn.execute(
            """
            INSERT INTO placement(page_id, slot_index, photo_id)
            VALUES (?, ?, ?)
            ON CONFLICT(page_id, slot_index) DO UPDATE SET
                photo_id = excluded.photo_id,
                fit_mode = 'fill', rotation = 0, pan_x = 0.5, pan_y = 0.5, zoom = 1.0
            """,
            (page_id, slot_index, photo_id),
        )
        row_id = cur.lastrowid or self._conn.execute(
            "SELECT id FROM placement WHERE page_id = ? AND slot_index = ?",
            (page_id, slot_index),
        ).fetchone()["id"]
        page = self.get_page(page_id)
        if page is not None:
            self._touch(page.print_album_id)
        self._conn.commit()
        row = self._conn.execute("SELECT * FROM placement WHERE id = ?", (row_id,)).fetchone()
        return _row_to_placement(row)

    def update_placement(
        self,
        placement_id: int,
        *,
        slot_index: int | None = None,
        photo_id: int | None = None,
        fit_mode: FitMode | None = None,
        rotation: int | None = None,
        pan_x: float | None = None,
        pan_y: float | None = None,
        zoom: float | None = None,
    ) -> None:
        row = self._conn.execute(
            "SELECT * FROM placement WHERE id = ?", (placement_id,)
        ).fetchone()
        if row is None:
            return
        current = _row_to_placement(row)
        self._conn.execute(
            """
            UPDATE placement
            SET slot_index = ?, photo_id = ?, fit_mode = ?, rotation = ?,
                pan_x = ?, pan_y = ?, zoom = ?
            WHERE id = ?
            """,
            (
                slot_index if slot_index is not None else current.slot_index,
                photo_id if photo_id is not None else current.photo_id,
                (fit_mode if fit_mode is not None else current.fit_mode).value,
                rotation if rotation is not None else current.rotation,
                pan_x if pan_x is not None else current.pan_x,
                pan_y if pan_y is not None else current.pan_y,
                zoom if zoom is not None else current.zoom,
                placement_id,
            ),
        )
        page = self.get_page(current.page_id)
        if page is not None:
            self._touch(page.print_album_id)
        self._conn.commit()

    def delete_placement(self, placement_id: int) -> None:
        row = self._conn.execute(
            "SELECT page_id FROM placement WHERE id = ?", (placement_id,)
        ).fetchone()
        self._conn.execute("DELETE FROM placement WHERE id = ?", (placement_id,))
        if row is not None:
            page = self.get_page(row["page_id"])
            if page is not None:
                self._touch(page.print_album_id)
        self._conn.commit()

    def placement_counts_for_album(self, print_album_id: int) -> dict[int, int]:
        """{photo_id: count} across every page in this print album -- powers the
        tray's "placed" badge (a photo may be placed more than once)."""
        rows = self._conn.execute(
            """
            SELECT pl.photo_id AS photo_id, COUNT(*) AS n
            FROM placement pl
            JOIN print_page pp ON pl.page_id = pp.id
            WHERE pp.print_album_id = ?
            GROUP BY pl.photo_id
            """,
            (print_album_id,),
        ).fetchall()
        return {r["photo_id"]: r["n"] for r in rows}
