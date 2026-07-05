# Photo Manager — Impact

**Doc:** 05 of 06 · Flow: Journeys → Stories → Layouts & Components → Actions → **Impact** → Code
**Status:** Draft — pending review
**Purpose:** Translate the 40 actions into engineering constraints across three lenses — the data model (concrete schema), performance at 100k-photo scale, and system-boundary behavior (drive loss, partial failure, concurrency). This schema is the direct input to Step 6 (Code).

---

## Part A — Data model

The whole app is one SQLite database plus a folder of thumbnail files. The DB and thumbnails live on the external/local photos root under a hidden `.photoindex/` directory, keeping the library portable (per the architecture decision). Original photos are read-only inputs — no action in `04-actions.md` writes to them.

### Core identity decision (from US-6.4)

A photo's identity is its **content hash**, not its path. Path is mutable metadata. This single decision is what lets tags, favorites, and album membership survive folder reorganization (A-2.7 moved-file handling) — they all key off the stable `photo.id` that the hash resolves to.

### Schema

```sql
-- One row per unique photo file discovered under the root.
CREATE TABLE photo (
    id           INTEGER PRIMARY KEY,
    content_hash TEXT NOT NULL UNIQUE,   -- stable identity (US-6.4)
    path         TEXT NOT NULL,          -- current location; mutable
    filename     TEXT NOT NULL,
    mtime        INTEGER NOT NULL,       -- for fast incremental diff (A-2.7)
    filesize     INTEGER NOT NULL,
    taken_at     INTEGER,               -- epoch; from EXIF, nullable (A-5.2)
    latitude     REAL,                  -- nullable (missing GPS is common)
    longitude    REAL,
    place        TEXT,                  -- reverse-geocoded from lat/lon (US-3.2)
    camera       TEXT,                  -- nullable
    width        INTEGER,
    height       INTEGER,
    thumb_path   TEXT,                  -- relative path within .photoindex/thumbs
    favorite     INTEGER NOT NULL DEFAULT 0,
    status       TEXT NOT NULL DEFAULT 'pending',
                 -- pending | indexed | error | missing | folder_missing
    indexed_at   INTEGER,
    embedding    BLOB                   -- Phase 2; NULL until embedded (A-8.3)
);

CREATE INDEX idx_photo_taken   ON photo(taken_at DESC);   -- home grid + date filter
CREATE INDEX idx_photo_place   ON photo(place);           -- place filter
CREATE INDEX idx_photo_camera  ON photo(camera);          -- camera filter
CREATE INDEX idx_photo_status  ON photo(status);          -- sync/indexing queries
CREATE INDEX idx_photo_hash    ON photo(content_hash);    -- dedup + move detection

-- Tags: layer 0. A tag is defined once, applied many times.
CREATE TABLE tag (
    id         INTEGER PRIMARY KEY,
    name       TEXT NOT NULL,
    name_lower TEXT NOT NULL UNIQUE      -- enforces case-insensitive dedup (A-6.1)
);

CREATE TABLE photo_tag (
    photo_id INTEGER NOT NULL REFERENCES photo(id) ON DELETE CASCADE,
    tag_id   INTEGER NOT NULL REFERENCES tag(id)   ON DELETE CASCADE,
    source   TEXT NOT NULL DEFAULT 'manual',       -- manual | auto (US-5.2)
    PRIMARY KEY (photo_id, tag_id)
);
CREATE INDEX idx_phototag_tag ON photo_tag(tag_id); -- "photos with tag X"

-- Records auto-tags the user removed, so re-indexing never reintroduces them (A-6.2/A-6.3).
CREATE TABLE tag_suppression (
    photo_id INTEGER NOT NULL REFERENCES photo(id) ON DELETE CASCADE,
    tag_id   INTEGER NOT NULL REFERENCES tag(id)   ON DELETE CASCADE,
    PRIMARY KEY (photo_id, tag_id)
);

-- Albums: layer 1. Superficial grouping — never affects photos (A-7.5 decision).
CREATE TABLE album (
    id         INTEGER PRIMARY KEY,
    name       TEXT NOT NULL,            -- duplicate names allowed (A-7.1)
    created_at INTEGER NOT NULL
);

CREATE TABLE album_photo (
    album_id INTEGER NOT NULL REFERENCES album(id) ON DELETE CASCADE,
    photo_id INTEGER NOT NULL REFERENCES photo(id) ON DELETE CASCADE,
    added_at INTEGER NOT NULL,
    PRIMARY KEY (album_id, photo_id)
);

-- Duplicate groups are just photos sharing a content_hash — no extra table needed.
-- The duplicate report (A-8.2) is: SELECT content_hash FROM photo GROUP BY content_hash HAVING COUNT(*) > 1.

-- Single-row app state: folder path, scan cursor, schema version, phase-2 readiness.
CREATE TABLE app_state (
    key   TEXT PRIMARY KEY,
    value TEXT
);
```

### Action → data model map

| Action(s) | Tables touched | Notes |
|---|---|---|
| A-2.1, A-2.2 | `photo` (insert/update) | Row created at discovery, enriched through pipeline |
| A-2.3 | `photo_tag` (insert, source=auto), respecting `tag_suppression` | Auto-tags skip any suppressed pair |
| A-2.7 | `photo` (path update on hash match; status→missing on disappearance) | Move = same hash, new path; never a delete |
| A-3.x | read-only queries on `photo` | Grid + selection are pure reads |
| A-4.x | read-only queries on `photo`, `photo_tag` | Filters are WHERE clauses on indexed columns |
| A-5.3 | `photo.favorite` | Single-column toggle |
| A-6.1 | `tag` (get-or-create by `name_lower`), `photo_tag` insert | Case-insensitive reuse enforced by unique index |
| A-6.2/A-6.3 | `photo_tag` delete; `tag_suppression` insert if removing an auto-tag | Correction persistence |
| A-6.4 | `photo_tag` batch in one transaction | All-or-nothing bulk edit |
| A-7.1 | `album` insert | — |
| A-7.3/A-7.4 | `album_photo` insert/delete | Membership only |
| A-7.5 | `album` delete → `album_photo` cascade | **`photo` untouched** — the A-7.5 principle, enforced structurally by cascade direction |
| A-8.1 | `photo.status` → folder_missing (old root) | Non-destructive folder change |
| A-8.3 | `photo.embedding` | Phase 2, one write per photo |

---

## Part B — Performance (target: smooth at 100k photos)

| Action(s) | Requirement | Approach |
|---|---|---|
| A-3.1 home load | First screen paint < ~500ms | Query is `ORDER BY taken_at DESC LIMIT <page>` on `idx_photo_taken`; never loads all rows |
| A-3.2 scroll | Smooth at 100k tiles (US-2.2) | Virtualized grid — render only visible + buffer; thumbnails lazy-loaded from disk by `thumb_path` |
| A-4.2/A-4.3 filter | Result + count < ~2s (US-3.5) | All filter columns are indexed; combined filters are ANDed WHERE clauses; count is a separate cheap `COUNT(*)` |
| A-2.x first scan | Hours is acceptable, but must be non-blocking + resumable | Background worker pool; scan cursor persisted in `app_state`; browsing available throughout (A-2.6) |
| A-6.4 bulk tag | Feels instant for typical selections | Single transaction; optimistic UI updates before commit confirms |
| A-8.3 embedding (P2) | One-time, overnight-scale | MLX on Apple Silicon; 100k embeddings ≈ few hundred MB, held in memory for search |
| A-4.5 semantic search (P2) | < ~1s | Brute-force cosine over in-memory embedding matrix — **no vector DB needed at this scale** |

Thumbnail storage math (from earlier sizing): ~25KB × 100k ≈ 2.5GB of thumbnails on disk — stored as files, not DB blobs, to keep the DB small and lazy-loading cheap.

---

## Part C — System boundaries & failure modes

The defining environmental fact: **the photos root can vanish mid-operation** (external drive unplugged, folder moved). Every action must degrade gracefully.

| Boundary event | Affected actions | Behavior |
|---|---|---|
| Source disconnected while browsing | A-3.x, A-5.x | Because `.photoindex/` (DB + thumbnails) lives on the source, disconnection means no data is reachable. App switches to a single "reconnect your photos source" state; browsing resumes automatically when the source returns (decision 3). No partial/degraded browse mode. |
| Drive disconnected mid-scan | A-2.x | Indexer pauses, marks in-flight work incomplete; on reconnect, resumes from cursor. No partial rows left half-written (row completion is transactional). |
| Drive disconnected mid-write (tag/album/favorite) | A-5.3, A-6.x, A-7.x | These write to the DB on the drive. If the DB is unreachable, the write fails and the optimistic UI rolls back with a non-blocking "couldn't save — drive disconnected" message. No original photo is ever at risk because originals are never written. |
| App force-quit mid-file | A-2.4 | Idempotent by hash: the partially-processed file is simply re-processed next run. No corruption because a photo row is only marked `indexed` after all its steps commit. |
| Bulk edit partial failure | A-6.4 | Whole batch is one transaction — rolls back entirely, user sees an error rather than a half-applied state. |
| Corrupt/unreadable photo file | A-2.2 | Row marked `status=error`, counted separately, skipped; never blocks the scan. Retried on next sync. |
| Two identical files (same hash) | A-2.7 | Both kept, both flagged as duplicates (view-only report, A-8.2). No auto-deletion anywhere in the app. |
| Vision auto-tag failure | A-2.3 | File is still indexed, just without auto-tags; retried next sync. Auto-tagging is best-effort, never a scan blocker. |
| Wrong folder picked by mistake | A-1.2, A-8.1 | Old index rows marked `folder_missing`, not deleted — re-pointing to the correct folder restores everything. Guards against accidental data loss. |

### Cross-cutting invariants (must hold for every action)

1. **Originals are immutable.** No code path writes to a photo file. Enforced by treating the root as read-only in the file layer.
2. **Curation is durable.** Tags, favorites, and album membership are keyed to `content_hash` identity and survive moves, renames, and re-scans (US-6.4).
3. **Every long operation is resumable.** Scan, sync, and embedding all persist a cursor and are idempotent by hash — quitting is always safe.
4. **The UI never blocks on I/O.** Indexing, syncing, and embedding are background jobs; the grid is always browsable.
5. **Albums are consequence-free.** Per A-7.5, no album operation can affect a photo, a tag, or a favorite — enforced structurally by cascade direction (album→album_photo only).

---

## Review decisions (resolved)

1. **DB location — photos root.** The SQLite DB and thumbnails live on the photos root under `.photoindex/`. The index travels with the drive and stays fully portable; the Mac holds no library data.
2. **`content_hash` fast-path — confirmed.** Identity uses path+size+mtime as a fast pre-check, computing the full content hash only when those change (or on first discovery). Keeps first scans fast while preserving reliable move/dedup detection.
3. **App requires the source connected — confirmed.** No secondary thumbnail cache on the Mac. Because the DB and thumbnails live under `.photoindex/` on the root, the app is fully functional only when the photos source is connected; with the source disconnected, the app simply prompts to reconnect rather than offering a degraded browse mode. This removes any need to copy data off the source and keeps the "originals + index both live on the drive" model clean.

### Consequence of decision 3 (simplification)

The earlier "browse the index with the drive disconnected" idea is **dropped**. The revised boundary behavior: if the photos root (and thus `.photoindex/`) is not connected, the app shows a single "reconnect your photos source" state and no library browsing until it returns. This makes the Part C table simpler — there is no partial-availability mode to design or test.
