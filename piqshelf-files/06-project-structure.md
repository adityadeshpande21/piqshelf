# Photo Manager — Project Structure & Versions

**Doc:** 06 of 06 · Flow: Journeys → Stories → Layouts & Components → Actions → Impact → **Code**
**Status:** Draft — pending review · This is the first Code-step artifact: the skeleton everything else is built into.
**Principle:** Separated by concern. Dependencies flow inward (UI → services → data/domain); the core never imports the UI, so the NiceGUI skin can be swapped without touching logic.

---

## Base versions (pinned)

| Component | Pin | Why |
|---|---|---|
| **Python** | **3.14.x** (latest stable) | 3.15 is beta until ~Oct 1 2026 and lacks reliable wheels for our native deps (pyobjc, mlx, pillow-heif). 3.14 still gives the newest stable interpreter. Play with 3.15 in a side venv, not the baseline. |
| NiceGUI | pin at install, lock in `uv.lock` | UI skin (native mode). MIT. |
| Pillow | pin at install | Thumbnails, image ops. |
| pillow-heif | pin at install | HEIC/HEIF decoding — essential for iPhone photos. Native wheels. |
| piexif / exifread (or Pillow's EXIF) | pin at install | EXIF extraction. Choose one during skeleton build. |
| reverse-geocoder (offline) | pin at install | GPS → place name, no network (US-3.2). |
| **Phase 2 only:** mlx, mlx-clip / mlx-embeddings | pin at install | Apple-Silicon semantic embeddings. Not installed until Phase 2. |
| **Phase 2 / Mac AI:** pyobjc-framework-Vision | pin at install | On-device auto-tagging, faces, OCR. Mac-only — kept behind an interface (see `ai/`). |

**Dev tooling:** `uv` (env + lockfile + resolver), `ruff` (lint + format), `pytest` (+ `pytest-asyncio` for the async job layer), `mypy` (types on the core).

> Exact patch pins get frozen in the lockfile at first install rather than guessed here, so the numbers are real and reproducible. This doc pins the *decisions* (which library, which major line); the lockfile pins the *bytes*.

---

## Top-level layout

```
photo-manager/
├── pyproject.toml            # project metadata, deps, tool config (ruff/mypy/pytest)
├── uv.lock                   # exact reproducible dependency versions
├── .python-version           # 3.14
├── .gitignore                # ignores .venv, .photoindex, __pycache__, build/
├── README.md
├── src/
│   └── photomanager/         # the one importable package (src-layout)
│       ├── __init__.py
│       ├── config/           # settings, paths, constants, version/env
│       ├── domain/           # pure entities: Photo, Tag, Album — zero dependencies
│       ├── data/             # persistence: connection, schema, migrations, repositories
│       ├── indexing/         # scan, hash, exif, thumbnails, sync — resumable jobs
│       ├── search/           # query building: metadata filters now, semantic later
│       ├── ai/               # provider interface + vision + embeddings + no-op fallback
│       ├── system/           # source/drive monitor, background job runner
│       ├── services/         # application layer: use-cases wiring the above together
│       └── ui/               # NiceGUI skin ONLY — thin, talks to services, never to data
│           ├── app.py        # entry point: builds the app, starts native window
│           ├── pages/        # one module per screen (grid, detail, albums, settings…)
│           └── components/   # reusable widgets (photo tile, filter chip, progress banner…)
├── tests/
│   ├── unit/                 # domain + repositories + search logic (fast, no drive)
│   ├── integration/          # indexing pipeline against a temp fixture library
│   └── fixtures/             # tiny sample photos + expected metadata
├── scripts/                  # dev utilities (seed a fake library, rebuild index…)
└── packaging/                # nicegui-pack / build config for the .app bundle
```

---

## Layer responsibilities (the "separated by concern" contract)

**`config/`** — All settings, the `.photoindex/` path resolution, constants. No logic. Everything else reads config; config imports nothing internal.

**`domain/`** — Plain data classes mirroring the schema entities (`Photo`, `Tag`, `Album`, job/status enums). No SQL, no I/O, no framework. This is the shared vocabulary every layer speaks. Depends on nothing.

**`data/`** — Owns SQLite. Holds the schema DDL (from `05-impact.md`), migrations, the connection, and one **repository per aggregate** (`PhotoRepository`, `TagRepository`, `AlbumRepository`). Repositories return `domain` objects; SQL lives nowhere else. This is the only layer that knows the database exists.

**`indexing/`** — The resumable pipeline: `scanner` (walk + fast path+size+mtime pre-check), `hasher` (content hash only when the pre-check changes), `exif`, `thumbnails`, `geocode`, and `sync` (diff → insert/update/mark-missing, move detection by hash). Writes through `data` repositories. Persists its cursor so quitting is always safe (invariant 3).

**`search/`** — Turns filter state + (Phase 2) a text query into repository calls. Metadata filters are indexed WHERE clauses; semantic search is brute-force cosine over the in-memory embedding matrix. Pure query construction — no UI, no direct SQL.

**`ai/`** — A single `TaggerProvider` / `EmbedderProvider` interface with three implementations: `vision_provider` (pyobjc, Mac), `mlx_provider` (embeddings, Mac), and `null_provider` (no-op fallback so the app runs anywhere). This is the one-file abstraction that keeps Mac-only code from leaking into the rest of the app.

**`system/`** — `source_monitor` (is the photos root mounted? — drives the "reconnect your source" state) and `job_runner` (the async background worker that runs indexing/sync/embedding without blocking the UI — invariant 4).

**`services/`** — The application layer. Use-case functions the UI calls: `start_indexing()`, `sync_now()`, `search_photos(filters)`, `toggle_favorite(id)`, `apply_tags(ids, tags)`, `create_album(name)`. Each orchestrates repositories + indexing + ai + system. **This is the app's public API to its own UI** — the seam that lets us swap NiceGUI for anything later.

**`ui/`** — The NiceGUI skin. Pages and components only. Calls `services`, renders `domain` objects, holds view state. Contains no business logic and never imports `data`, `indexing`, or `ai` directly. If this whole folder were deleted, the app's brain would still be intact and testable.

---

## Dependency rule (enforced, not just aspirational)

```
ui ──> services ──> { indexing, search, ai, system, data } ──> domain
                                                    data ──────> domain
config is importable by all;  domain imports nothing internal
```

No arrows point backward. A quick `ruff`/import-linter rule in CI can fail the build if, say, `data` ever imports `ui` — turning the architecture into something the tooling protects rather than something we have to remember.

---

## How the phases map onto this structure

- **Phase 1a (walking skeleton):** `config`, `domain`, `data` (schema + PhotoRepository), `indexing` (scan + hash + exif + thumbnails), `system` (source_monitor + job_runner), `services` (start_indexing, search_photos), `ui` (grid page + tile/progress components). `ai` ships as `null_provider` only.
- **Phase 1b:** fill in `search` filters, `TagRepository`/`AlbumRepository`, the detail/albums/settings pages, and `sync`.
- **Phase 2:** add `ai/mlx_provider` + `ai/vision_provider`, the `embedding` column usage, and enable the semantic search box. No Phase 1 module gets rewritten — new code slots into existing seams.

---

## Review decisions (resolved)

1. **Env/packaging tool — `uv`.** Confirmed. Single tool for venv + lockfile + resolution; `uv.lock` is the reproducible pin of record.
2. **Python pin — 3.14 stable.** Confirmed as the project baseline for native-wheel compatibility. Experiments with 3.15 beta happen in a throwaway side venv, never the baseline.
3. **EXIF library — deferred to skeleton build (open, low-stakes).** Start with Pillow's built-in EXIF reading; only add `piexif`/`exifread` if real photos expose gaps. This choice is isolated inside `indexing/exif` and changes nothing else, so it's safe to settle empirically during Phase 1a.
