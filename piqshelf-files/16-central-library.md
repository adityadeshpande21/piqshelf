# Central Library (Stage 3)

**Status:** Built on `feature/central_library`. Needs a trial with real drives on a Mac.
**Goal:** one place for people and everything else the user adds, whatever drive the photos are on.

## Why

Until 0.2 every photo folder had its own database beside the photos (AD-2). A person named in one folder was a stranger in the next, only one folder could be open at a time, and names and face data travelled with the drive.

## Decisions

| # | Decision | Why | Consequence |
|---|---|---|---|
| AD-17 | **One SQLite library on the Mac**, in `~/Library/Application Support/PiqShelf/library.db` | Faces can only be compared when they are in one place. The internal disk is also faster and safer for a database than a drive that gets unplugged. | The library no longer travels with the drive. Replaces AD-2. |
| AD-18 | **Folders may be away**; everything except opening their photos still works | People and albums shouldn't disappear with a drive | Queries use `here()`: indexed, and the drive is connected. Replaces AD-6. |
| AD-19 | Thumbnails stay beside the photos | About 39 KB each, so about 40 GB for a million photos, against about 1 GB for the library | A drive that can't be written to gets its thumbnails on the Mac |
| AD-20 | A drive is recognised by its volume id | Names and mount points change | Paths are rewritten when a drive turns up elsewhere |
| AD-21 | Identical files on several drives are one photo | They share tags and people | A copy on a connected drive stands in while the other one is away |
| AD-22 | Old libraries are merged in, in one transaction, and renamed | Nothing the user did is lost, and an interrupted move leaves no half-finished library | People with the same name and photos with the same contents become one |
| AD-23 | A daily copy, two kept | Names can't be worked out again | |

## Tables

`source` (path, label, `volume_id`, `inside` = place on that drive, `connected`, `unfinished`, `thumbs_on_mac`) · `photo.source_id` · `photo_copy.source_id`

## Flow

`sources.refresh` every two seconds: which folders are here, and where → `use_connected_copies` → `resume_pending` scans what is due. A scan goes through all connected folders: move an old library in if there is one → `run_sync` → people → daily copy.

## Measured with one million photos (test machine, 2 cores)

Moving an old library in 14 s · first page 1.1 s · people page 1.0 s · daily copy 1.3 s · removing a folder 25 s
