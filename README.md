# PiqShelf

Local-first photo manager for macOS. Index, browse, tag, and organize your photo library — fully on-device, no cloud, no accounts, no writes to your originals.

## What it does

- **Indexes** a local folder or external drive into a lightweight SQLite database stored alongside your photos (`.photoindex/`)
- **Browses** your library by month with fast thumbnail scrolling
- **Filters** by date range, place, camera, tag, or favorites — combinable
- **Tags** photos manually; auto-tagging via Apple Vision in Phase 2
- **Albums** for curated groupings — deleting an album never touches the photos
- **Syncs incrementally** — detects new, changed, moved, and deleted files; preserves tags and favorites across folder moves
- **Portable index** — plug the same drive into any Mac and everything is there

## Requirements

- macOS (native window via pywebview)
- Python 3.14 (managed by `uv`)

## Setup

```bash
# Install uv if you don't have it
curl -LsSf https://astral.sh/uv/install.sh | sh

# Install dependencies and run
uv run piqshelf
```

On first launch, choose the folder or drive that contains your photos. The app creates `.photoindex/` there and begins scanning in the background.

## Development

```bash
# Run tests
uv run pytest

# Lint
uv run ruff check src/

# Type-check
uv run mypy src/photomanager/

# Architecture contract check (UI must not import data/indexing/ai directly)
uv run lint-imports
```

## Architecture

```
ui ──> services ──> { indexing, search, ai, system, data } ──> domain
```

The `services` layer is the only surface the UI touches. `config` and `domain` are importable by all. The constraint is enforced by `import-linter` on every test run.

The index and thumbnails live on the source drive under `.photoindex/` — the library is self-contained and portable.

## Project status

| Phase | Status | Scope |
|---|---|---|
| 1a — Walking skeleton | Done | Scan, index, thumbnail grid, onboarding, scan resume |
| 1b — Full Phase 1 | Done | Filters, detail view, tags, albums, incremental sync with move detection |
| 2 — AI & semantic search | Planned | Apple Vision auto-tagging, MLX CLIP embeddings, description search |
