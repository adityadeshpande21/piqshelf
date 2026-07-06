# Photo Manager — Print Albums (Stage 2) — Impact

**Doc:** 11 · Stage 2 flow: Journeys → Stories → Layouts & Components → Actions → **Impact** → Structure
**Status:** Reviewed and approved — review decisions folded in below
**Purpose:** Translate the Stage 2 actions (A-9…A-12) into engineering constraints across the same three lenses as doc 05 — data model, performance, and system boundaries. This schema is the direct input to the Structure step.

---

## Part A — Data model

### Where templates live (core decision)

Layout templates are **app assets, not user data**. Each template is a versioned definition shipped with the app: a stable string `template_id`, a paper size, a label, and a list of slot rectangles in **millimeters** (`x, y, w, h` from the sheet's top-left), authored to respect printer-safe margins. User databases reference templates by id only.

Consequences: no template geometry migrates through user DBs; the library grows with app updates; and **a released `template_id` is an immutable contract** — its geometry is never changed (that would silently re-crop existing pages). Improvements ship as new ids.

### Schema additions

```sql
-- One row per print album. Lives in the same .photoindex/index.db.
CREATE TABLE print_album (
    id                 INTEGER PRIMARY KEY,
    name               TEXT NOT NULL,
    source_album_id    INTEGER REFERENCES album(id) ON DELETE SET NULL,
                       -- nullable: the print album SURVIVES source-album deletion
    paper_size         TEXT NOT NULL,        -- 'A4' | 'Letter' | ... fixed at creation
    cut_guides         INTEGER NOT NULL DEFAULT 0,   -- A-12.5, off by default
    created_at         INTEGER NOT NULL,
    updated_at         INTEGER NOT NULL,     -- bumped by every edit; drives fingerprint
    render_fingerprint TEXT,                 -- state hash at last successful render (A-12.2)
    last_viewed_page   INTEGER               -- reopen where you left off (A-9.3)
);

-- Ordered pages within a print album.
CREATE TABLE print_page (
    id              INTEGER PRIMARY KEY,
    print_album_id  INTEGER NOT NULL REFERENCES print_album(id) ON DELETE CASCADE,
    position        INTEGER NOT NULL,        -- A-10.4 reorder
    template_id     TEXT NOT NULL            -- references the app's template assets
);
CREATE INDEX idx_page_album ON print_page(print_album_id, position);

-- One filled slot. The crop transform lives here.
CREATE TABLE placement (
    id          INTEGER PRIMARY KEY,
    page_id     INTEGER NOT NULL REFERENCES print_page(id) ON DELETE CASCADE,
    slot_index  INTEGER NOT NULL,            -- index into the template's slot list
    photo_id    INTEGER NOT NULL REFERENCES photo(id),
    fit_mode    TEXT NOT NULL DEFAULT 'fill',   -- 'fill' | 'fit' (US-8.3)
    rotation    INTEGER NOT NULL DEFAULT 0,     -- 0 | 90 | 180 | 270
    pan_x       REAL NOT NULL DEFAULT 0.5,      -- normalized crop-window center
    pan_y       REAL NOT NULL DEFAULT 0.5,
    zoom        REAL NOT NULL DEFAULT 1.0,
    UNIQUE(page_id, slot_index)
);
CREATE INDEX idx_placement_photo ON placement(photo_id);  -- tray badge counts (US-8.7)
```

Schema version bumps by one; the migration is purely additive — no Stage 1 table changes.

### Identity & cascade discipline

- `placement.photo_id` keys off the stable content-hash-backed photo id (AD-3), so arrangements survive folder reorganization (US-10.3). Placements are **independent of album membership** (doc 10 decision 1) — the tray reads the source album live; placements never do.
- Cascade direction is strictly downward: `print_album → print_page → placement`, and nothing else. No path exists from any print entity to `photo`, `tag`, or `album` — the structural enforcement of the AD-9 extension (US-8.4, US-10.4).
- `album` deletion sets `source_album_id` to NULL: pages and placements are fully intact; the tray is simply empty. **Stage 1 touch-point:** the A-7.5 album-delete confirmation gains one line when print albums reference the album ("N print albums use this album as their tray; they will keep their pages").

### Render artifacts

Rendered PDFs are files, not blobs (the AD-7 pattern): `.photoindex/prints/<print_album_id>.pdf`, on the source, so a rendered album travels with the drive (AD-2). `render_fingerprint` — a hash over (paper, cut_guides, ordered pages, templates, placements, transforms) — decides cache reuse: unchanged fingerprint means reprint costs zero render (A-12.2).

---

## Part B — Performance

The editor and the renderer have opposite performance profiles, and the design keeps them strictly apart:

- **Editing is thumbnail-only.** The canvas, tray, page rail, and crop adjuster all render from existing `.photoindex/thumbs/` — no full-resolution decode ever happens in the editing loop. Every slot interaction should land under ~100 ms.
- **Pre-flight is arithmetic, not decoding.** Derived DPI = photo pixel dimensions (already in the `photo` row) ÷ slot size in inches. A 100-page album pre-flights in well under a second with zero file I/O.
- **Render is the heaviest job the app runs** — per page: decode originals at full resolution (HEIC decode dominates, the same cost center as first-scan thumbnailing), apply the stored transform, compose at exact physical size, append to the PDF. It therefore always runs in the background job zone with the progress banner, never inline.
- **Memory is bounded to one page.** Pages render and stream into the PDF one at a time; peak memory ≈ one composed page (A4 at 300 DPI ≈ 2480×3508 px ≈ 35 MB RGB) plus one decoding photo — never the whole album.
- **Compose resolution:** slots composite at 300 DPI; photos downscale to fit, and are never upscaled beyond native pixels (a low-res photo prints at its honest resolution — which is exactly what the 150 DPI pre-flight warning predicted).
- **PDF weight:** full-res crops embed as high-quality JPEG; expect a few MB per page — a 20-page A4 album lands in the tens of MB, trivial for local disk and OS print queues.

| Target | Budget |
|---|---|
| Slot fill / swap / remove | < 100 ms perceived |
| Crop adjuster open + live pan/zoom | Thumbnail-smooth, no decode |
| Pre-flight, 100-page album | < 1 s |
| Render throughput | Decode-bound; seconds per page acceptable — always background, always resumable |
| Reprint, unchanged fingerprint | 0 render — cached PDF reused |

---

## Part C — System boundaries

| Situation | Behavior |
|---|---|
| Source disconnected while editing | Standard "reconnect your source" state (AD-6) — the editor is unavailable, nothing is lost (every edit already committed) |
| Source disconnected mid-render | Job pauses at the current page boundary, persists its cursor, resumes on reconnect — invariant 3, same as scan/sync |
| A placed photo is `missing`/`error` at render time | Pre-flight flagged it; if the user continued anyway, the slot renders **blank** and the completion notice lists skipped placements — warn-never-block extends through the render itself |
| Disk full during render | Job fails with a plain message; the partial PDF is removed; the album's data is untouched |
| Edits made while a render is running | The render reads a consistent snapshot (WAL) taken at job start and completes against it; its fingerprint no longer matches the album, so the output step notes "changed since render" and offers a re-render |
| App crash / force-quit mid-edit | Nothing to recover: every action was its own committed transaction (US-10.1) |
| Concurrency | Renders run in the job zone; all placement edits flow through the single-writer path — no new concurrency machinery, Stage 1's model absorbs Stage 2 unchanged |

---

## Invariants (extending doc 05's list)

6. **Print albums are consequence-free downward.** No operation on a print album, page, or placement can reach a photo, tag, favorite, or album — enforced by cascade direction, not convention.
7. **Template ids are immutable contracts.** Shipped geometry never changes under an existing id.
8. **Physical units end-to-end.** All layout geometry is stored and computed in millimeters; pixels appear only inside the renderer. DPI is always derived, never stored or chosen.
9. **Render is cache-keyed and resumable.** Fingerprint decides reuse; interruption is a pause, not a failure.

---

## Review decisions (resolved)

1. **No re-linking — confirmed.** An orphaned print album (source album deleted) keeps its pages and placements, renders and prints fine, but its tray stays empty; no new tray album can be attached in v1.
2. **Blank-slot render — confirmed.** A `missing`/`error` photo at render time yields a blank slot plus a skipped-placements report at completion, never a failed job — warn-never-block extends through the render.
