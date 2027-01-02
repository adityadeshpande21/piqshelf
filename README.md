# PiqShelf

Local-first photo manager for macOS. Index, browse, tag, and organize your photo library, find the people in it, and share their photos — fully on-device, no cloud, no accounts, no writes to your originals.

## What it does

- **Indexes** any number of folders and external drives into one SQLite library on your Mac
- **Browses** your library by month with fast thumbnail scrolling
- **Finds people** — groups faces, asks "Who is this?", and learns from every correction
- **Shares** a person's photos by WhatsApp, AirDrop, Messages, Mail or a folder, and next time offers only the new ones
- **Filters** by date range, people, place, camera, tag, or favorites — combinable
- **Tags** photos manually; auto-tagging via Apple Vision in Phase 2
- **Albums** for curated groupings — deleting an album never touches the photos
- **Syncs incrementally** — detects new, edited, copied, moved, and deleted files; preserves tags, favorites and names across folder moves and edits
- **Knows your drives** — unplug one and its photos wait; people, names and albums stay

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

On first launch, choose the folder or drive that contains your photos. The app begins scanning in the background. Add more folders later in **Settings**.

## People

1. Leave **Find people too** ticked on the first screen, or open **People** later and press **Find people**. The first time, two small face models are downloaded (39 MB, checked against a fingerprint). Photos and faces never leave the Mac.
2. **Who is this?** Type a name once per person. If someone shows up twice, give both the same name and they become one.
3. Open a person to answer **Is this Aai too?**, or select photos and press **Not Aai**. Corrections are remembered for good. In a single photo, use the pencil beside a face.
4. **Not someone I need** sets a group aside (strangers, statues, pets). You can bring it back at the bottom of the page.
5. In **Library**, the **People** filter takes several names and finds photos with all of them.

Young children look alike to face models, so the app is stricter with them: one child may appear as several people. Check children's photos before you share them.

## Sharing

1. Open a person and press **Share**. Everything is selected; click photos to leave them out. In **Library**, select photos and press **Share**.
2. **Copy for WhatsApp** puts the photos on the clipboard: open the chat and press ⌘V. AirDrop, Messages, Mail and **Save to a folder** are there too.
3. Press **They're sent**, and next time only photos that person hasn't had yet are offered.

What goes out is a JPEG copy that keeps the date it was taken and nothing else: no location, no camera details, no names. Originals are never changed. Temporary copies are in `~/Library/Caches/PiqShelf/Sharing` and are cleared after two days.

## Where everything is kept

| What | Where |
|---|---|
| Names, faces, tags, albums, favorites, sharing history, print albums | `~/Library/Application Support/PiqShelf/library.db` on your Mac |
| Daily copies of that library (the last two) | `~/Library/Application Support/PiqShelf/Backups` |
| Thumbnails | `.piqshelf/thumbs` in each photo folder, because a million of them take about 40 GB |
| Your photos | Where they are. PiqShelf only reads them |

One library covers every folder and drive, so a person you name once is the same person everywhere. Add and remove folders in **Settings > Photo Folders**. A million photos need about 1 GB for the library.

- **Unplugged drives:** their photos are hidden until the drive is back. People, names and albums stay. A drive is recognised even after you rename it.
- **The same photo on two drives** counts as one photo and opens from whichever drive is connected.
- **Another Mac** starts with an empty library. To move everything, quit PiqShelf and copy the `PiqShelf` folder above.
- **To go back to a daily copy,** quit PiqShelf, delete `library.db`, `library.db-wal` and `library.db-shm`, and rename the copy to `library.db`.

**Coming from 0.2 or earlier?** The library used to be in `.piqshelf/index.db` inside the photo folder. The first scan moves it in and renames the old file to `index.moved-to-mac.db`. Once you have checked that your names and albums are there, you can delete that file and the `faces` and `prints` folders beside it. Until then, anyone who has the drive has the old names too.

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

## Credits

Face finding: YuNet (MIT). Face comparison: SFace (Apache 2.0). Recognising young children: learned from FairFace (CC BY 4.0).

## Architecture

```
ui ──> services ──> { indexing, search, ai, system, data } ──> domain
```

The `services` layer is the only surface the UI touches. `config` and `domain` are importable by all. The constraint is enforced by `import-linter` on every test run.

The library lives on the Mac; only thumbnails are kept beside the photos. See `piqshelf-files/16-central-library.md`.

## Project status

| Phase | Status | Scope |
|---|---|---|
| 1a — Walking skeleton | Done | Scan, index, thumbnail grid, onboarding, scan resume |
| 1b — Full Phase 1 | Done | Filters, detail view, tags, albums, incremental sync with move detection |
| Stage 3 — People and sharing | Built, needs a trial on a Mac | Face grouping, naming, corrections, sharing with history, one library for all drives |
| 2 — AI & semantic search | Planned | Apple Vision auto-tagging, MLX CLIP embeddings, description search |
