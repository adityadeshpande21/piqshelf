# PiqShelf

Local-first photo manager for macOS. Index, browse, tag, and organize your photo library, find the people in it, and share their photos — fully on-device, no cloud, no accounts, no writes to your originals.

## What it does

- **All your folders in one place** — every folder you scanned is in the sidebar, with its subfolders; open one, search in it, or scan just that one again
- **Events** — groups photos into functions, festivals, trips and outings by date, place and folder ("Trip to Mahabaleshwar", "Diwali 2023")
- **Finds people** — groups faces, asks "Who is this?", and learns from every correction
- **Shares** a person's photos, or a whole event, by WhatsApp, AirDrop, Messages, Mail or a folder, and next time offers a person only the new ones
- **Tags** festivals, family functions, trips, food and paperwork by itself, from a list made for Indian families, in English and Marathi
- **One search box** for people, places, tags, years, folders and events, and for what a photo shows ("children at the beach", "समुद्रावर खेळणारी मुले")
- **Browses** a million photos by month, never cropped
- **Opens** JPEG, HEIC, PNG, TIFF, WebP and camera RAW files: CR3, CR2, NEF, ARW, DNG, RAF, RW2, ORF and more. A RAW file and the JPEG of the same shot are one photo
- **Albums and prints** — deleting an album never touches the photos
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

On first launch, choose the folder or drive that contains your photos. The app begins scanning in the background. Add more folders later with the plus in the sidebar.

## Folders and scanning

- Point at a folder in the sidebar and open its **More** menu (the three dots) to scan it for new photos, read every photo again, find people again or work out tags again. This works for any subfolder too.
- Folders are checked by themselves when PiqShelf starts and when their drive is connected. Switch that off for a folder in **Settings**.
- Click the line at the bottom of the sidebar to see what is running and what comes next, to pause or stop it, and to see what each scan found.
- Files that can't be read are listed on the folder's page, with the reason.

## Events

Events are worked out after every scan. Change a name with the pencil; join an event with the one before or after it, or hide it, from its **More** menu. A folder name that says what happened ("Kedar lagna") becomes the name of the event.

## Tags and searching by description

The first time, a picture model is downloaded (785 MB, checked against a fingerprint). It runs on the Mac.

- Open a tag to answer **Do these fit?** for the doubtful ones. Remove a wrong tag from a photo and it never comes back.
- **Choose tags** switches tags off, or makes one stricter or looser. **New tag** adds your own: describe what the photos show, and PiqShelf looks for it.
- **Coming from 0.3 or earlier?** The labels the app used to add by itself ("structure", "liquid", "people") are removed once. Tags you typed stay. A copy of the library from before is kept in `Backups/before-version-8.db`.

## People

1. Leave **Find the people in them** ticked on the first screen, or open **People** later and press **Find people**. The first time, two small face models are downloaded (39 MB, checked against a fingerprint). Photos and faces never leave the Mac.
2. **Who is this?** Type a name once per person. If someone shows up twice, give both the same name and they become one.
3. Open a person to answer **Is this Aai too?**, or select photos and press **Not Aai**. Corrections are remembered for good. In a single photo, use the pencil beside a face.
4. **Not someone I need** sets a group aside (strangers, statues, pets). You can bring it back from the **More** menu. Groups that are really dogs or drawings on greeting cards are set aside by themselves.
5. The **People** filter takes several names and finds photos with all of them.

Young children look alike to face models, so the app is stricter with them: one child may appear as several people. Check children's photos before you share them.

## Sharing

1. Open a person or an event and press **Share**. Everything is chosen; click photos to leave them out. Anywhere else, select photos and press **Share**.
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

One library covers every folder and drive, so a person you name once is the same person everywhere. A million photos need about 4 GB for the library, most of it for searching by description.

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

Face finding: YuNet (MIT). Face comparison: SFace (Apache 2.0). Recognising young children: learned from FairFace (CC BY 4.0). Tags and search: SigLIP 2 by Google (Apache 2.0), in the ONNX version of onnx-community. RAW files: LibRaw (LGPL 2.1) through rawpy (MIT). Typeface: Mukta by Ek Type (SIL Open Font Licence). Festival dates: the "holidays" project (MIT).

## Architecture

```
ui ──> services ──> { indexing, search, ai, system, data } ──> domain
```

The `services` layer is the only surface the UI touches. `config` and `domain` are importable by all. The constraint is enforced by `import-linter` on every test run.

The library lives on the Mac; only thumbnails are kept beside the photos. See `piqshelf-files/16-central-library.md`, and `17-folders-events-and-tags.md` for folders, events, tags and the screens, and `18-camera-raw-files.md` for RAW files.

## Project status

| Phase | Status | Scope |
|---|---|---|
| 1a — Walking skeleton | Done | Scan, index, thumbnail grid, onboarding, scan resume |
| 1b — Full Phase 1 | Done | Filters, detail view, tags, albums, incremental sync with move detection |
| Stage 3 — People and sharing | Built, needs a trial on a Mac | Face grouping, naming, corrections, sharing with history, one library for all drives |
| Stage 4 — Folders, events, tags, new screens | Built, needs a trial on a Mac | Folder browsing and re-scanning, events, tags for Indian families, search by description, new interface |
