"""Moves a library that an older version kept beside the photos into the central one.

Ids are shifted so they can't clash; a photo, tag or person the central library already
knows is joined with it instead of being added twice. Everything happens in one
transaction: either all of it arrives or nothing does.
"""

from __future__ import annotations

import sqlite3
from pathlib import Path

from photomanager.data.schema import ensure_schema

INDEX_NAME, MOVED_NAME = "index.db", "index.moved-to-mac.db"


def legacy_index(folder: Path) -> Path | None:
    path = folder / ".piqshelf" / INDEX_NAME
    try:
        return path if path.is_file() else None
    except OSError:
        return None


def import_legacy(conn: sqlite3.Connection, index: Path, source_id: int, workspace: Path) -> int:
    """Returns how many photos came in. The old index is renamed, never deleted."""
    workspace.mkdir(parents=True, exist_ok=True)
    copy = workspace / "importing.db"
    copy.unlink(missing_ok=True)
    try:
        old = sqlite3.connect(str(index))
        new = sqlite3.connect(str(copy))
        new.row_factory = sqlite3.Row
        try:
            old.backup(new)
            new.execute("PRAGMA journal_mode = DELETE")
            ensure_schema(new)  # the old one may predate people, copies or sharing
        finally:
            new.close()
            old.close()
        conn.execute("ATTACH DATABASE ? AS old", (str(copy),))
        try:
            with conn:
                count = _merge(conn, source_id)
        finally:
            conn.execute("DETACH DATABASE old")
    finally:
        copy.unlink(missing_ok=True)
    try:
        index.rename(index.with_name(MOVED_NAME))
        for leftover in ("-wal", "-shm"):
            index.with_name(INDEX_NAME + leftover).unlink(missing_ok=True)
    except OSError:
        pass  # a read-only drive: services.sources remembers that this one was moved in
    return count


def _columns(conn: sqlite3.Connection, table: str) -> list[str]:
    return [r["name"] for r in conn.execute(f"PRAGMA main.table_info({table})")]


def _merge(conn: sqlite3.Connection, source_id: int) -> int:
    def after(table: str) -> int:
        return int(conn.execute(f"SELECT IFNULL(MAX(id), 0) FROM main.{table}").fetchone()[0])

    conn.execute("BEGIN")
    for name in ("map_photo", "map_tag", "map_person", "map_album"):
        conn.execute(f"DROP TABLE IF EXISTS temp.{name}")
        conn.execute(f"CREATE TEMP TABLE {name}(old INTEGER PRIMARY KEY, new INTEGER NOT NULL, fresh INTEGER NOT NULL)")

    # photos: the same contents are the same photo
    conn.execute(
        "INSERT INTO map_photo SELECT o.id, IFNULL(m.id, o.id + ?), m.id IS NULL "
        "FROM old.photo o LEFT JOIN main.photo m ON m.content_hash = o.content_hash",
        (after("photo"),),
    )
    columns = [c for c in _columns(conn, "photo") if c not in ("id", "source_id")]
    listed = ", ".join(columns)
    conn.execute(
        f"INSERT INTO main.photo(id, source_id, {listed}) SELECT m.new, ?, {', '.join('o.' + c for c in columns)} "
        "FROM old.photo o JOIN map_photo m ON m.old = o.id WHERE m.fresh",
        (source_id,),
    )
    conn.execute(
        "UPDATE main.photo SET favorite = 1 WHERE id IN "
        "(SELECT m.new FROM old.photo o JOIN map_photo m ON m.old = o.id WHERE o.favorite AND NOT m.fresh)"
    )
    conn.execute(
        "INSERT OR IGNORE INTO main.photo_copy(path, photo_id, source_id, mtime, filesize) "
        "SELECT o.path, m.new, ?1, o.mtime, o.filesize FROM old.photo o JOIN map_photo m ON m.old = o.id "
        "WHERE NOT m.fresh AND o.status = 'indexed' "
        "UNION ALL SELECT c.path, m.new, ?1, c.mtime, c.filesize FROM old.photo_copy c JOIN map_photo m ON m.old = c.photo_id",
        (source_id,),
    )

    # tags by name
    conn.execute("INSERT OR IGNORE INTO main.tag(name, name_lower) SELECT name, name_lower FROM old.tag")
    conn.execute(
        "INSERT INTO map_tag SELECT o.id, t.id, 0 FROM old.tag o JOIN main.tag t ON t.name_lower = o.name_lower"
    )
    conn.execute(
        "INSERT OR IGNORE INTO main.photo_tag(photo_id, tag_id, source) SELECT p.new, t.new, o.source "
        "FROM old.photo_tag o JOIN map_photo p ON p.old = o.photo_id JOIN map_tag t ON t.old = o.tag_id"
    )
    conn.execute(
        "INSERT OR IGNORE INTO main.tag_suppression(photo_id, tag_id) SELECT p.new, t.new "
        "FROM old.tag_suppression o JOIN map_photo p ON p.old = o.photo_id JOIN map_tag t ON t.old = o.tag_id"
    )

    # albums and prints come along as they are
    conn.execute("INSERT INTO map_album SELECT id, id + ?, 1 FROM old.album", (after("album"),))
    conn.execute(
        "INSERT INTO main.album(id, name, created_at) SELECT m.new, o.name, o.created_at "
        "FROM old.album o JOIN map_album m ON m.old = o.id"
    )
    conn.execute(
        "INSERT OR IGNORE INTO main.album_photo(album_id, photo_id, added_at) SELECT a.new, p.new, o.added_at "
        "FROM old.album_photo o JOIN map_album a ON a.old = o.album_id JOIN map_photo p ON p.old = o.photo_id"
    )
    print_album, page, placement = after("print_album"), after("print_page"), after("placement")
    conn.execute(
        "INSERT INTO main.print_album(id, name, source_album_id, paper_size, cut_guides, border_width_mm, "
        "border_color, created_at, updated_at, render_fingerprint, last_viewed_page) "
        "SELECT o.id + ?, o.name, a.new, o.paper_size, o.cut_guides, o.border_width_mm, o.border_color, "
        "o.created_at, o.updated_at, NULL, o.last_viewed_page + ? "
        "FROM old.print_album o LEFT JOIN map_album a ON a.old = o.source_album_id",
        (print_album, page),
    )
    conn.execute(
        "INSERT INTO main.print_page(id, print_album_id, position, template_id) "
        "SELECT id + ?, print_album_id + ?, position, template_id FROM old.print_page",
        (page, print_album),
    )
    conn.execute(
        "INSERT INTO main.placement(id, page_id, slot_index, photo_id, fit_mode, rotation, pan_x, pan_y, zoom) "
        "SELECT o.id + ?, o.page_id + ?, o.slot_index, p.new, o.fit_mode, o.rotation, o.pan_x, o.pan_y, o.zoom "
        "FROM old.placement o JOIN map_photo p ON p.old = o.photo_id",
        (placement, page),
    )

    _merge_people(conn, after)
    conn.execute(
        "INSERT OR IGNORE INTO main.app_state(key, value) "
        "SELECT key, value FROM old.app_state WHERE key = 'embed_cursor'"
    )
    return int(conn.execute("SELECT COUNT(*) FROM map_photo").fetchone()[0])


def _merge_people(conn: sqlite3.Connection, after) -> None:  # type: ignore[no-untyped-def]
    known = {
        r["name"].casefold(): r["id"]
        for r in conn.execute("SELECT id, name FROM main.person WHERE name IS NOT NULL")
    }
    shift = after("person")
    for r in conn.execute("SELECT * FROM old.person").fetchall():
        same = known.get(r["name"].casefold()) if r["name"] else None
        conn.execute(
            "INSERT INTO map_person VALUES (?, ?, ?)", (r["id"], same or r["id"] + shift, int(same is None))
        )
    conn.execute(
        "INSERT INTO main.person(id, name, hidden, created_at) SELECT m.new, o.name, o.hidden, o.created_at "
        "FROM old.person o JOIN map_person m ON m.old = o.id WHERE m.fresh"
    )
    # Faces of a photo that was already here are here too, or will be found by the next scan.
    faces = after("face")
    fresh = "JOIN map_photo p ON p.old = o.photo_id AND p.fresh"
    conn.execute(
        "INSERT INTO main.face(id, photo_id, x, y, w, h, score, px, turn, person_id, sure) "
        "SELECT o.id + ?, p.new, o.x, o.y, o.w, o.h, o.score, o.px, o.turn, q.new, o.sure "
        f"FROM old.face o {fresh} LEFT JOIN map_person q ON q.old = o.person_id",
        (faces,),
    )
    conn.execute(
        "INSERT INTO main.face_vector(face_id, vector) SELECT v.face_id + ?, v.vector "
        f"FROM old.face_vector v JOIN old.face o ON o.id = v.face_id {fresh}",
        (faces,),
    )
    conn.execute(
        "INSERT OR IGNORE INTO main.not_person(face_id, person_id) SELECT n.face_id + ?, q.new "
        f"FROM old.not_person n JOIN old.face o ON o.id = n.face_id {fresh} JOIN map_person q ON q.old = n.person_id",
        (faces,),
    )
    conn.execute(
        "INSERT OR IGNORE INTO main.shared_photo(person_id, photo_id, sent_at) SELECT q.new, p.new, o.sent_at "
        "FROM old.shared_photo o JOIN map_photo p ON p.old = o.photo_id JOIN map_person q ON q.old = o.person_id"
    )
