from __future__ import annotations

import sqlite3

from photomanager.config.constants import SCHEMA_VERSION, SCHEMA_VERSION_KEY

SCHEMA_DDL = """
-- Photo folders. One library covers all of them, on any number of drives.
CREATE TABLE IF NOT EXISTS source (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    path          TEXT NOT NULL UNIQUE,
    label         TEXT NOT NULL,
    volume_id     TEXT,
    inside        TEXT,
    connected     INTEGER NOT NULL DEFAULT 1,
    unfinished    INTEGER NOT NULL DEFAULT 1,
    thumbs_on_mac INTEGER NOT NULL DEFAULT 0,
    added_at      INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS photo (
    id           INTEGER PRIMARY KEY,
    content_hash TEXT NOT NULL UNIQUE,
    path         TEXT NOT NULL,
    filename     TEXT NOT NULL,
    mtime        INTEGER NOT NULL,
    filesize     INTEGER NOT NULL,
    taken_at     INTEGER,
    latitude     REAL,
    longitude    REAL,
    place        TEXT,
    camera       TEXT,
    width        INTEGER,
    height       INTEGER,
    thumb_path   TEXT,
    favorite     INTEGER NOT NULL DEFAULT 0,
    status       TEXT NOT NULL DEFAULT 'pending',
    indexed_at   INTEGER,
    embedding    BLOB
);

CREATE INDEX IF NOT EXISTS idx_photo_taken  ON photo(taken_at DESC);
CREATE INDEX IF NOT EXISTS idx_photo_place  ON photo(place);
CREATE INDEX IF NOT EXISTS idx_photo_camera ON photo(camera);
CREATE INDEX IF NOT EXISTS idx_photo_status ON photo(status);
CREATE INDEX IF NOT EXISTS idx_photo_hash   ON photo(content_hash);
CREATE INDEX IF NOT EXISTS idx_photo_path   ON photo(path);

-- Further files with exactly the same contents as a photo.
CREATE TABLE IF NOT EXISTS photo_copy (
    path      TEXT PRIMARY KEY,
    photo_id  INTEGER NOT NULL REFERENCES photo(id) ON DELETE CASCADE,
    mtime     INTEGER NOT NULL,
    filesize  INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_copy_photo ON photo_copy(photo_id);

CREATE TABLE IF NOT EXISTS tag (
    id         INTEGER PRIMARY KEY,
    name       TEXT NOT NULL,
    name_lower TEXT NOT NULL UNIQUE
);

CREATE TABLE IF NOT EXISTS photo_tag (
    photo_id INTEGER NOT NULL REFERENCES photo(id) ON DELETE CASCADE,
    tag_id   INTEGER NOT NULL REFERENCES tag(id)   ON DELETE CASCADE,
    source   TEXT NOT NULL DEFAULT 'manual',
    PRIMARY KEY (photo_id, tag_id)
);
CREATE INDEX IF NOT EXISTS idx_phototag_tag ON photo_tag(tag_id);

CREATE TABLE IF NOT EXISTS tag_suppression (
    photo_id INTEGER NOT NULL REFERENCES photo(id) ON DELETE CASCADE,
    tag_id   INTEGER NOT NULL REFERENCES tag(id)   ON DELETE CASCADE,
    PRIMARY KEY (photo_id, tag_id)
);

CREATE TABLE IF NOT EXISTS album (
    id         INTEGER PRIMARY KEY,
    name       TEXT NOT NULL,
    created_at INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS album_photo (
    album_id INTEGER NOT NULL REFERENCES album(id)  ON DELETE CASCADE,
    photo_id INTEGER NOT NULL REFERENCES photo(id)  ON DELETE CASCADE,
    added_at INTEGER NOT NULL,
    PRIMARY KEY (album_id, photo_id)
);

-- A person is a group of faces. name is NULL until the user says who it is. hidden = 1:
-- the user doesn't want to see this group (a stranger, a statue).
CREATE TABLE IF NOT EXISTS person (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    name       TEXT,
    hidden     INTEGER NOT NULL DEFAULT 0,
    created_at INTEGER NOT NULL
);

-- sure = 1: the user said who this is. 0: the app thinks so.
CREATE TABLE IF NOT EXISTS face (
    id        INTEGER PRIMARY KEY AUTOINCREMENT,
    photo_id  INTEGER NOT NULL REFERENCES photo(id) ON DELETE CASCADE,
    x         REAL NOT NULL,
    y         REAL NOT NULL,
    w         REAL NOT NULL,
    h         REAL NOT NULL,
    score     REAL NOT NULL,
    px        REAL NOT NULL,
    turn      REAL,
    person_id INTEGER REFERENCES person(id) ON DELETE SET NULL,
    sure      INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS idx_face_photo  ON face(photo_id);
CREATE INDEX IF NOT EXISTS idx_face_person ON face(person_id, photo_id);

CREATE TABLE IF NOT EXISTS face_vector (
    face_id INTEGER PRIMARY KEY REFERENCES face(id) ON DELETE CASCADE,
    vector  BLOB NOT NULL
);

-- Corrections: this face is not this person. Never suggested again.
CREATE TABLE IF NOT EXISTS not_person (
    face_id   INTEGER NOT NULL REFERENCES face(id)   ON DELETE CASCADE,
    person_id INTEGER NOT NULL REFERENCES person(id) ON DELETE CASCADE,
    PRIMARY KEY (face_id, person_id)
) WITHOUT ROWID;
CREATE INDEX IF NOT EXISTS idx_not_person ON not_person(person_id);

-- Photos already sent to a person, so that next time only the new ones are offered.
CREATE TABLE IF NOT EXISTS shared_photo (
    person_id INTEGER NOT NULL REFERENCES person(id) ON DELETE CASCADE,
    photo_id  INTEGER NOT NULL REFERENCES photo(id)  ON DELETE CASCADE,
    sent_at   INTEGER NOT NULL,
    PRIMARY KEY (person_id, photo_id)
) WITHOUT ROWID;
CREATE INDEX IF NOT EXISTS idx_shared_photo ON shared_photo(photo_id);

CREATE TABLE IF NOT EXISTS app_state (
    key   TEXT PRIMARY KEY,
    value TEXT
);

CREATE TABLE IF NOT EXISTS print_album (
    id                 INTEGER PRIMARY KEY,
    name               TEXT NOT NULL,
    source_album_id    INTEGER REFERENCES album(id) ON DELETE SET NULL,
    paper_size         TEXT NOT NULL,
    cut_guides         INTEGER NOT NULL DEFAULT 0,
    border_width_mm    REAL NOT NULL DEFAULT 0.0,
    border_color       TEXT NOT NULL DEFAULT '#FFFFFF',
    created_at         INTEGER NOT NULL,
    updated_at         INTEGER NOT NULL,
    render_fingerprint TEXT,
    last_viewed_page   INTEGER
);

CREATE TABLE IF NOT EXISTS print_page (
    id              INTEGER PRIMARY KEY,
    print_album_id  INTEGER NOT NULL REFERENCES print_album(id) ON DELETE CASCADE,
    position        INTEGER NOT NULL,
    template_id     TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_page_album ON print_page(print_album_id, position);

CREATE TABLE IF NOT EXISTS placement (
    id          INTEGER PRIMARY KEY,
    page_id     INTEGER NOT NULL REFERENCES print_page(id) ON DELETE CASCADE,
    slot_index  INTEGER NOT NULL,
    photo_id    INTEGER NOT NULL REFERENCES photo(id),
    fit_mode    TEXT NOT NULL DEFAULT 'fill',
    rotation    INTEGER NOT NULL DEFAULT 0,
    pan_x       REAL NOT NULL DEFAULT 0.5,
    pan_y       REAL NOT NULL DEFAULT 0.5,
    zoom        REAL NOT NULL DEFAULT 1.0,
    UNIQUE(page_id, slot_index)
);
CREATE INDEX IF NOT EXISTS idx_placement_photo ON placement(photo_id);
"""


def _ensure_column(conn: sqlite3.Connection, table: str, column: str, column_ddl: str) -> None:
    """Adds `column` to `table` if it's missing. CREATE TABLE IF NOT EXISTS only
    covers brand-new installs -- a table created by an earlier app version
    needs its new columns added via ALTER TABLE (SQLite has no
    "ADD COLUMN IF NOT EXISTS", hence the PRAGMA check)."""
    existing = {row["name"] for row in conn.execute(f"PRAGMA table_info({table})").fetchall()}
    if column not in existing:
        conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {column_ddl}")


def ensure_schema(conn: sqlite3.Connection) -> None:
    conn.executescript(SCHEMA_DDL)
    _ensure_column(conn, "photo", "source_id", "INTEGER REFERENCES source(id)")
    _ensure_column(conn, "photo_copy", "source_id", "INTEGER REFERENCES source(id)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_photo_source ON photo(source_id)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_copy_source ON photo_copy(source_id)")
    _ensure_column(conn, "photo", "meta_version", "INTEGER NOT NULL DEFAULT 0")
    _ensure_column(conn, "photo", "faces_version", "INTEGER NOT NULL DEFAULT 0")
    _ensure_column(conn, "print_album", "border_width_mm", "REAL NOT NULL DEFAULT 0.0")
    _ensure_column(conn, "print_album", "border_color", "TEXT NOT NULL DEFAULT '#FFFFFF'")
    conn.execute(
        "INSERT INTO app_state(key, value) VALUES (?, ?) "
        "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
        (SCHEMA_VERSION_KEY, str(SCHEMA_VERSION)),
    )
    conn.commit()
