# Photo Manager — Software Design Document (SDD)

**Status:** Draft — pending review
**Role:** The single authoritative design reference. Consolidates the design decisions distributed across docs 01–06 and adds the connective tissue not captured elsewhere: architectural rationale, module interfaces, interaction flows, the concurrency model, and consolidated non-functional requirements.
**Companion docs:** 01 Journeys · 02 Stories · 03 Layouts & Components · 04 Actions · 05 Impact (schema) · 06 Project Structure (layout + versions). This SDD does not restate them in full; it references them and fills the gaps.

---

## 1. Introduction

### 1.1 Purpose
A local-first photo management app for a home user on a Mac. Photos live in a local folder or on an external drive; the app indexes them once, then provides fast browsing, metadata filtering, tagging, albums, and (Phase 2) semantic "search by description." All processing is on-device.

### 1.2 Scope
Phase 1: index, browse, filter, tag (auto + manual), favorites, albums, incremental sync. Phase 2: on-device auto-tagging via Apple Vision and semantic search via MLX CLIP embeddings. Out of scope (all phases): editing/deleting original files, duplicate *cleanup*, videos, cloud/accounts/sync.

### 1.3 Definitions
- **Source / photos root** — the folder or drive containing the originals.
- **`.photoindex/`** — hidden directory on the source holding the SQLite DB and thumbnails.
- **Index** — the SQLite database; the app's model of the library.
- **Layer 0 / Layer 1** — tags (fine-grained) / albums (curated groupings). Non-exclusive.
- **Provider** — a pluggable AI implementation (Vision, MLX, or no-op).

---

## 2. Architectural overview

A single-process desktop application with a **layered, UI-agnostic architecture**. A pure-Python core owns all logic and state; a thin NiceGUI skin renders it. Dependencies flow strictly inward:

```
ui ──> services ──> { indexing, search, ai, system, data } ──> domain
                                              data ──────────> domain
config: importable by all      domain: imports nothing internal
```

The `services` layer is the app's internal public API — the only surface the UI touches. This seam is what makes the UI swappable and the core fully testable without a UI or an attached drive.

The runtime has two concurrent zones: the **async UI zone** (NiceGUI event loop) and the **background job zone** (worker(s) running scan/sync/embedding). They communicate through the job runner and a shared SQLite database under strict single-writer discipline (§7).

---

## 3. Architectural decisions & rationale

Each decision below was made in docs 01–06; collected here with the "why" so the design reads as one argument.

| # | Decision | Rationale | Consequence |
|---|---|---|---|
| AD-1 | **UI-agnostic core**; UI talks only to `services` | Lets the UI be swapped (Streamlit→NiceGUI→native someday) and lets the core be unit-tested headless | `ui` may not import `data`/`indexing`/`ai`; enforced by an import-linter rule in CI |
| AD-2 *(replaced by AD-17, doc 16)* | **Index + thumbnails live on the source** under `.photoindex/` | Library is portable — plug the drive into any machine and everything is there | App is only functional when the source is connected (AD-6) |
| AD-3 | **Content-hash identity**, not path | Tags/favorites/albums must survive folder reorganization (US-6.4) | Curation keys off stable `photo.id`; moves are path updates, never delete+create |
| AD-4 | **Hash fast-path**: path+size+mtime pre-check, full hash only on change | Avoids hashing 100k files every scan while keeping move/dedup detection reliable | Slightly more scan logic; big I/O saving |
| AD-5 | **AI behind a provider interface** with a no-op fallback | Quarantines Mac-only code (pyobjc/MLX); app runs anywhere; Phase 2 slots in without touching Phase 1 | Core depends on an interface, never on Apple frameworks directly |
| AD-6 *(replaced by AD-18, doc 16)* | **Source-connected-only**, no Mac-side cache | Keeps the "originals + index both on the drive" model clean; removes a whole partial-availability mode | Disconnected → one "reconnect your source" state, no degraded browse |
| AD-7 | **Thumbnails as files**, not DB blobs | Keeps the DB small and lazy-loading cheap (~2.5 GB thumbs at 100k photos) | `photo.thumb_path` points into `.photoindex/thumbs/` |
| AD-8 | **Brute-force vector search** (Phase 2), no vector DB | At ≤100k photos the embedding matrix fits in memory; cosine scan is <1s | Simpler stack; revisit only past ~1M photos |
| AD-9 | **Albums are consequence-free** | A superficial grouping layer must never endanger photos | Enforced structurally: cascade runs album→album_photo only, never to photo |

---

## 4. Data design

### 4.1 Store
One SQLite database (`.photoindex/index.db`) plus `.photoindex/thumbs/`. Full schema is authoritative in **05-impact.md §Part A** and not duplicated here. Summary of entities: `photo` (identity + metadata + status + Phase-2 embedding), `tag` + `photo_tag` (layer 0, with `source` provenance), `tag_suppression` (durable auto-tag corrections), `album` + `album_photo` (layer 1), `app_state` (folder path, scan cursor, schema version, Phase-2 readiness).

### 4.2 Identity & data flow
A file on disk → resolved to a `photo` row by content hash (AD-3). The row moves through a status lifecycle:

```
pending ──(exif+thumb ok)──> indexed
   │                            │
   ├──(unreadable)──> error     ├──(file gone at sync)──> missing
   └──(root changed, A-8.1)──────────────────────────────> folder_missing
```

`indexed` is only set after all per-file steps commit, so an interrupted file is simply re-processed (idempotent by hash).

### 4.3 SQLite configuration
- **WAL mode** — concurrent readers during a write; required for the UI to read while the job zone writes.
- **`foreign_keys = ON`** — cascade behavior (AD-9) depends on it.
- **Single writer** — see §7.

---

## 5. Component (module) design

Package responsibilities are specified in **06-project-structure.md**; this section adds the **interfaces** — the contracts between layers. Signatures are indicative, not final code.

### 5.1 `domain/` — entities
Plain dataclasses: `Photo`, `Tag`, `Album`, and enums `PhotoStatus`, `TagSource`, `JobKind`, `JobState`. No I/O.

### 5.2 `data/` — repositories (the only SQL)
```
class PhotoRepository:
    def get(id) -> Photo | None
    def by_hash(content_hash) -> Photo | None
    def query(filters: FilterSet, page: Page) -> list[Photo]
    def count(filters: FilterSet) -> int
    def upsert(photo: Photo) -> int
    def set_status(id, status) -> None
    def set_favorite(id, value: bool) -> None
    def duplicates() -> list[list[Photo]]

class TagRepository:
    def get_or_create(name) -> Tag            # case-insensitive via name_lower
    def tags_for(photo_id) -> list[Tag]
    def add(photo_id, tag_id, source) -> None
    def remove(photo_id, tag_id) -> None
    def suppress(photo_id, tag_id) -> None    # durable auto-tag correction
    def is_suppressed(photo_id, tag_id) -> bool

class AlbumRepository:
    def create(name) -> Album
    def rename(id, name) -> None
    def delete(id) -> None                     # cascades to album_photo ONLY
    def add_photo(album_id, photo_id) -> None
    def remove_photo(album_id, photo_id) -> None
    def photos_in(album_id, page) -> list[Photo]
```

### 5.3 `indexing/` — the pipeline
`scanner` (walk + fast-path diff) · `hasher` (conditional content hash) · `exif` · `thumbnails` · `geocode` (offline GPS→place) · `sync` (diff → insert/update/mark-missing; move detection by hash). Emits progress events to the job runner. Writes via `data`.

### 5.4 `search/` — query construction
Builds a `FilterSet` (date range, place, tag, camera, file type, favorite) into repository calls. Phase 2 adds `semantic(query_text) -> ranked ids` via cosine over the in-memory embedding matrix, composable with metadata filters.

### 5.5 `ai/` — provider interface (AD-5)
```
class TaggerProvider(Protocol):
    def tag(image_path) -> list[str]          # scenes/objects/text/faces-present

class EmbedderProvider(Protocol):
    def embed_image(image_path) -> bytes
    def embed_text(query) -> bytes

# Implementations: vision_provider (pyobjc), mlx_provider (MLX), null_provider (no-op).
# The active provider is chosen at startup by capability detection; the rest of the app
# never imports Apple frameworks.
```

### 5.6 `system/`
`source_monitor` (is the root mounted? path still valid?) drives the reconnect state (AD-6). `job_runner` (§7) owns background execution and progress.

### 5.7 `services/` — application API (the UI's only surface)
```
# lifecycle
choose_source(path) · current_source() · source_connected() -> bool
start_indexing() · pause_indexing() · resume_indexing() · sync_now()
prepare_semantic_search()            # Phase 2: download model + embed pass
job_status() -> JobProgress          # for the progress banner

# read
search_photos(filters, page) -> Page[Photo]
photo_detail(id) -> PhotoDetail      # metadata + tags + albums
list_albums() · album_photos(id, page)
duplicate_report() -> list[list[Photo]]

# write (all index-only; never touch originals)
toggle_favorite(id)
apply_tags(ids, add=[], remove=[])   # bulk-safe, single transaction
create_album(name) · rename_album(id, name) · delete_album(id)
add_to_album(album_id, ids) · remove_from_album(album_id, id)
```

### 5.8 `ui/`
Pages (grid, detail, albums, settings, onboarding/reconnect) and reusable components (photo tile, filter chip, progress banner, tag editor). Holds view state only; every mutation and query goes through `services`.

---

## 6. Key interaction flows

Textual sequences for the paths that cross the most layers. (`▸` = call, `◂` = return/event.)

### 6.1 First-run indexing (J1)
1. UI ▸ `services.choose_source(path)` → validates readable, writes `app_state.source_path`.
2. UI ▸ `services.start_indexing()` → job_runner enqueues a `SCAN` job, returns immediately.
3. Job zone: `scanner` walks the root; for each file, fast-path diff (AD-4) decides new/changed.
4. Per new file (transaction): `hasher` → `exif` → `thumbnails` → `geocode` → `PhotoRepository.upsert` → status `indexed`. If `ai` provider is non-null, `tag(...)` writes `source=auto` rows (skipping suppressed pairs).
5. Job zone ◂ emits progress after each file; UI banner polls `services.job_status()`.
6. UI ▸ `services.search_photos(...)` at any time → shows indexed-so-far photos (AD non-blocking). Scan cursor persisted continuously → safe to quit (invariant 3).

### 6.2 Incremental sync with move detection (J6 / A-2.7)
1. On launch or "Sync now": `sync` diffs disk vs. index by path+size+mtime.
2. **New path, hash matches an existing row** → it's a *move*: update `photo.path` in place; tags/favorites/albums preserved (AD-3). No new row.
3. **Path gone, no other copy** → `status = missing` (not deleted).
4. **Two live paths, same hash** → both kept, surfaced in the duplicate report (view-only).
5. New files run the §6.1 per-file pipeline.

### 6.3 Search + filter round trip (J3)
1. UI chip change → builds `FilterSet` → ▸ `services.search_photos(filters, page)`.
2. `search` → `PhotoRepository.query` (indexed WHERE clauses, ANDed) + `count`.
3. ◂ page of `Photo` + total count → grid re-renders, count label updates (<2s target, US-3.5).
4. Removing one chip re-runs with the rest intact.

### 6.4 Auto-tag correction (US-5.2 / A-6.3)
1. UI removes an auto-tag → ▸ `services.apply_tags(id, remove=[tag])`.
2. `TagRepository.remove(...)` then, because it was `source=auto`, `suppress(...)`.
3. Next re-index: step 4 of §6.1 checks `is_suppressed` and never re-adds it. Correction is durable.

### 6.5 Source disconnected (AD-6)
1. `source_monitor` detects the root is gone → emits `SOURCE_LOST`.
2. `services` calls fail fast; UI switches to the single "reconnect your source" state.
3. On reconnect → `SOURCE_BACK` → UI restores; any interrupted job resumes from cursor.

---

## 7. Concurrency model

The tension: NiceGUI runs an asyncio event loop that must stay responsive, while indexing is CPU- and I/O-bound (hashing, thumbnailing, EXIF, ML). Design:

- **Job zone off the event loop.** Background jobs run in a worker (thread pool for Phase 1 I/O-bound work; a process or MLX's own scheduling for Phase 2 compute). The UI never awaits a long job — it fires a `services` call that enqueues and returns.
- **Single writer, many readers.** The `job_runner` owns the one write connection; the UI uses read-only connections. SQLite in **WAL mode** allows UI reads to proceed during writes. This sidesteps writer-writer contention entirely — all mutations (tags, favorites, albums, index updates) are funneled through the job/service write path and serialized.
- **Progress by polling a snapshot.** Jobs publish an in-memory `JobProgress` (count done/total, phase, ETA, state); the UI banner reads it on a timer. No shared mutable state crosses the boundary except this snapshot and the DB.
- **Transactions = the unit of durability.** One file's enrichment is one transaction; a bulk tag edit is one transaction (all-or-nothing, A-6.4). `indexed`/`missing`/`folder_missing` transitions commit atomically, which is what makes every interruption safe (invariant 3).
- **Cancellation & pause** cooperate at file boundaries: a paused job finishes the current file, persists the cursor, and stops — never mid-write.

---

## 8. Cross-cutting concerns

### 8.1 Originals are immutable (invariant 1)
The file layer opens the source **read-only**; no module has a write path to an original. This is the app's foundational safety guarantee and the reason "delete/cleanup" is out of scope everywhere.

### 8.2 Error handling
Per-file errors are contained (`status=error`, counted, skipped, retried next sync) and never abort a scan. Write failures under disconnection roll back the optimistic UI with a non-blocking message. Raw exceptions are never surfaced to the user; the UI shows plain, actionable copy (per CDS content rules).

### 8.3 Privacy & security
Fully local by design: no network calls except the one-time Phase-2 model download (AD-5/A-8.3), which lands in `.photoindex/`. No telemetry, no accounts, no cloud. Photos never leave the machine. This is a core product property, not a setting.

### 8.4 Resumability (invariant 3)
Scan, sync, and embedding persist a cursor in `app_state` and are idempotent by hash. Quitting or unplugging is always safe.

---

## 9. Non-functional requirements (consolidated)

| NFR | Target | Source |
|---|---|---|
| Home load | First paint < ~500 ms | 05 §B |
| Grid scroll | Smooth at 100k photos (virtualized) | US-2.2 |
| Filter round trip | Result + count < ~2 s | US-3.5 |
| Semantic search (P2) | < ~1 s | 05 §B |
| First scan | Hours acceptable; must be non-blocking + resumable | 05 §B |
| Portability | Library fully self-contained on the source | AD-2 |
| Offline | 100% on-device (bar one-time model download) | 8.3 |
| Startup footprint (P1) | ~100–150 MB packaged | 06 |
| Immutability | Zero writes to originals | invariant 1 |

---

## 10. Technology stack

Python 3.14 (stable baseline) · `uv` env/lockfile · NiceGUI native mode (UI) · SQLite/WAL · Pillow + pillow-heif (thumbnails, HEIC) · offline reverse-geocoder. **Phase 2:** pyobjc-framework-Vision (auto-tag/faces/OCR) + MLX / mlx-clip (embeddings). Packaging via `nicegui-pack`. Full rationale and pins in **06-project-structure.md**.

---

## 11. Traceability

| SDD section | Backed by |
|---|---|
| §2–3 architecture & decisions | 06 (layout), threaded through 01–05 |
| §4 data design | **05 §A** (authoritative schema) |
| §5 module interfaces | 06 (responsibilities) + this doc (contracts) |
| §6 interaction flows | **04 actions** (A-1…A-8) |
| §7 concurrency | new here (was implicit in 05 invariants 3–4) |
| §8 cross-cutting | **05 §C** invariants + 03 privacy |
| §9 NFRs | **05 §B** + 02 stories |
| §10 stack | **06 versions** |

The one area this SDD *originates* rather than consolidates is §7 (concurrency model) and the §5.7 `services` API surface — both were implied but never written down. Everything else traces back to an existing doc.

---

## 12. Open items & risks

1. **Worker model for Phase 1** — thread pool vs. a single worker thread. Thread pool parallelizes thumbnailing across cores but complicates the single-writer rule (workers must hand writes to the writer, not write directly). Recommend starting single-worker for the skeleton, parallelizing thumbnail *generation* (pure CPU, no DB) only if scan speed demands it. **Decide during Phase 1a.**
2. **EXIF library** — Pillow built-in vs. piexif/exifread; deferred to skeleton build (06 decision 3).
3. **HEIC thumbnailing throughput** — pillow-heif decode cost on a large iPhone library is unmeasured; validate against real photos early, as it sets the first-scan duration.
4. **Vision/MLX version drift (Phase 2)** — Apple framework behavior can shift across macOS versions; the provider interface (AD-5) contains the blast radius, but real-device testing is required before relying on it.
