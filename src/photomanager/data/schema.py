from __future__ import annotations

import sqlite3

from photomanager.config.constants import SCHEMA_VERSION, SCHEMA_VERSION_KEY

SCHEMA_DDL = """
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

CREATE TABLE IF NOT EXISTS app_state (
    key   TEXT PRIMARY KEY,
    value TEXT
);
"""


def ensure_schema(conn: sqlite3.Connection) -> None:
    conn.executescript(SCHEMA_DDL)
    row = conn.execute(
        "SELECT value FROM app_state WHERE key = ?", (SCHEMA_VERSION_KEY,)
    ).fetchone()
    if row is None:
        conn.execute(
            "INSERT INTO app_state(key, value) VALUES (?, ?)",
            (SCHEMA_VERSION_KEY, str(SCHEMA_VERSION)),
        )
        conn.commit()
