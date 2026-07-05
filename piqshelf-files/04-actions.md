# Photo Manager — Actions

**Doc:** 04 of 06 · Flow: Journeys → Stories → Layouts & Components → **Actions** → Impact → Code
**Status:** Draft — pending review
**Granularity note:** Each row is a single user-triggered interaction: the trigger, the system's response, the resulting data/state change, and edge-case handling. Traceable back to the story (US-x.y) and screen (see `03-layouts-components.md`) it implements.

**Defaults locked in from the layouts review:**
1. Description search box is shown but disabled until Phase 2 embeddings are ready.
2. Tag editing is inline chip-add only for Phase 1 (no rename/merge screen).
3. Albums have no nesting and no manual reordering in v1.

---

## 1. Onboarding / folder picker

| # | Action | Trigger | System response | Data/state change | Edge cases |
|---|---|---|---|---|---|
| A-1.1 | Open folder picker | User clicks "Choose folder" on first run | Native OS folder dialog opens | none yet | User cancels dialog → stay on onboarding screen, no error |
| A-1.2 | Confirm folder selection | User selects a folder and confirms | App validates path is readable; transitions to indexing screen | Folder path saved to app config | Path unreadable/permission denied → inline error, stay on picker, suggest checking permissions |
| A-1.3 | Change folder later | User opens Settings → "change photos folder" (US-1.2) | Same picker reopens | New path replaces old; triggers a fresh scan against the new root | Old index is not deleted automatically — see A-8.1 |

## 2. Indexing / sync progress

| # | Action | Trigger | System response | Data/state change | Edge cases |
|---|---|---|---|---|---|
| A-2.1 | Background scan starts | Folder confirmed (A-1.2), or app launch with pending changes (US-6.1) | Progress banner appears; file walk begins | Index rows created per new file (path, hash, mtime) as discovered | Empty folder → banner shows "0 photos found," offers folder re-pick |
| A-2.2 | EXIF + thumbnail extraction per file | Indexer reaches a file | Thumbnail generated, EXIF parsed, row updated | `taken_at`, `lat/lon`, `camera`, `thumb_path` populated | Corrupt/unreadable file → row marked `error`, skipped, counted separately from progress total (US-1.4 note) |
| A-2.3 | Auto-tagging per file | After A-2.2 completes for a file | On-device Vision call runs; tags written with `source=auto` | Rows added to `photo_tags` (US-1.4) | Vision call fails/times out → file indexed without auto-tags, retried on next sync |
| A-2.4 | Pause indexing | User clicks Pause | Background workers stop after current file | In-progress file completes; queue position persisted | App force-quit mid-file → partial file is re-processed next run (idempotent by hash) |
| A-2.5 | Resume indexing | User clicks Resume, or app relaunch with incomplete scan | Workers resume from persisted queue position | none new | none |
| A-2.6 | Browse during indexing | User clicks "Browse library" (or navigates away) | Progress banner collapses to a small header icon; grid shows indexed photos so far | none | Grid must not block or show placeholder skeletons for *unscanned* files — only for scanned-but-not-thumbnailed |
| A-2.7 | Incremental sync (US-6.1) | User clicks Sync, or on every app launch | Folder diffed against index by path + mtime + hash | New files → A-2.1 pipeline; removed files → row marked `missing` (not deleted, see A-8.2); moved files → matched by hash, path updated in place (US-6.4) | Two files hash-identical → duplicate flag set (US-6.3), both kept |

## 3. Library grid (home)

| # | Action | Trigger | System response | Data/state change | Edge cases |
|---|---|---|---|---|---|
| A-3.1 | Load home grid | App opens post-onboarding | Query: all photos, newest first, grouped by month | none | Zero photos indexed yet → empty state pointing to indexing progress, not a blank grid |
| A-3.2 | Scroll grid | User scrolls | Virtualized rendering loads next batch of tiles | none | 100k+ library → must stay smooth (US-2.2); only visible + buffer rows rendered |
| A-3.3 | Open photo | User clicks a tile | Navigates to Photo detail (US-2.3) for that photo, with prev/next context = current filtered set | none | none |
| A-3.4 | Multi-select tiles | User cmd/shift-clicks tiles, or drags a selection box | Tiles show selected state; a bulk action bar appears | Selection held in UI state only | Selecting across scroll boundary → selection persists as user scrolls |
| A-3.5 | Bulk tag / bulk album-add | User multi-selects, then acts (US-5.1) | Opens Tag editor modal (bulk variant, see Section 6) | On save: tags/album membership applied to all selected photos | Selection includes a photo already having the tag → no duplicate row created |

## 4. Filter panel (attached to grid)

| # | Action | Trigger | System response | Data/state change | Edge cases |
|---|---|---|---|---|---|
| A-4.1 | Open a filter dropdown | User clicks a chip (Date/Place/Tag/Camera) | Dropdown opens with facet-specific options (date range picker, place list, tag list, camera list) | none | Facet has zero distinct values (e.g., no photos have GPS) → dropdown shows "No data for this filter" |
| A-4.2 | Apply a filter | User picks a value and confirms | Grid re-queries with that filter added; chip shows active state + value; result count updates (US-3.5) | Active filter state held in UI/session, not persisted across launches | none |
| A-4.3 | Combine filters | User applies a second/third filter while others are active | Grid re-queries with all active filters ANDed together (US-3.4) | none | Combination yields zero results → grid shows "No photos match these filters," each chip individually removable from that empty state |
| A-4.4 | Remove one filter | User clicks the x on an active chip | Grid re-queries with that filter dropped, others retained | none | none |
| A-4.5 | Type in description search box | User types free text *(Phase 2)* | Box is visibly present but disabled until embeddings exist; disabled state shows a tooltip pointing to Settings → "prepare semantic search" (US-4.4) | none in Phase 1 | Phase 2: on submit, runs semantic query, combinable with active metadata filters (US-4.3) |

## 5. Photo detail / lightbox

| # | Action | Trigger | System response | Data/state change | Edge cases |
|---|---|---|---|---|---|
| A-5.1 | Navigate next/previous | User clicks chevron or presses arrow key (US-2.3) | Loads adjacent photo in the current filtered set (not whole library) | none | At last/first photo → chevron disables or loops, pick one (flag for review) |
| A-5.2 | View metadata | Detail screen open | Metadata panel renders taken date, place, camera, tags, albums (US-2.4) | none | Missing GPS/camera (older files) → field shows "Not available," not blank |
| A-5.3 | Toggle favorite | User clicks Favorite button (US-5.3) | Button state flips; heart badge appears on grid tile | `favorite=true/false` on photo row | none |
| A-5.4 | Open tag editor from detail | User clicks "Edit tags" | Inline chip-add UI appears in the metadata panel (single-photo variant) | none until save | none |
| A-5.5 | Add to album from detail | User clicks "Add to album" | Small picker lists existing albums + "create new" | On confirm: photo added to album's membership set | Photo already in that album → picker shows it as checked, no duplicate |
| A-5.6 | Close detail view | User clicks close/Esc | Returns to grid at the same scroll position | none | none |

## 6. Tag editor

| # | Action | Trigger | System response | Data/state change | Edge cases |
|---|---|---|---|---|---|
| A-6.1 | Add a tag | User types a tag name and confirms (Enter or "+ add") | Tag chip appears immediately (optimistic UI) | `photo_tags` row inserted, `source=manual` | Tag name matches an existing tag (case-insensitive) → reuses existing tag id, doesn't create a near-duplicate |
| A-6.2 | Remove a tag | User clicks x on a tag chip | Chip disappears immediately | `photo_tags` row deleted | Removing an auto-tag records the correction so the same false-positive isn't silently re-added on next auto-tag pass (US-5.2) |
| A-6.3 | Correct an auto-tag | User removes an auto-generated tag and optionally adds the right one | Same as A-6.1/A-6.2, tagged with provenance | `source=manual` on the new tag; suppressed auto-tag recorded so re-indexing won't reintroduce it | none |
| A-6.4 | Bulk apply (from grid multi-select, A-3.5) | User adds/removes tags in the bulk modal, clicks Apply | Same insert/delete logic runs once per selected photo | Multiple `photo_tags` rows affected in one transaction | Partial failure mid-batch → transaction rolls back, user sees an error rather than a half-applied bulk edit |

## 7. Albums view

| # | Action | Trigger | System response | Data/state change | Edge cases |
|---|---|---|---|---|---|
| A-7.1 | Create album | User clicks "New album," names it | Album row created; appears in albums list | New row in `albums` table | Duplicate album name → allowed (albums are identified by id, not name), but a soft warning is shown |
| A-7.2 | Open album | User clicks an album card | Navigates to album detail (grid component reused, filtered to membership, US-5.5) | none | Empty album → grid shows "No photos yet" + an "Add photos" prompt |
| A-7.3 | Add photo(s) to album | From detail view (A-5.5) or grid bulk action (A-3.5) | Membership row(s) added | `album_photos` join rows inserted | none |
| A-7.4 | Remove photo from album | User removes it from within album detail view | Membership row deleted; photo itself untouched | `album_photos` row deleted | Photo remains in other albums/tags unaffected |
| A-7.5 | Rename/delete album | User edits album from albums list | Name updated, or album deleted after confirmation | Album row updated/deleted; `album_photos` rows cascade-deleted; **photos themselves are never touched** | Delete requires an explicit confirm step (irreversible for the album, not the photos) |

## 8. Settings / sync status

| # | Action | Trigger | System response | Data/state change | Edge cases |
|---|---|---|---|---|---|
| A-8.1 | Change photos folder | See A-1.3 | New scan begins against new root | Old index rows for the old root are retained but marked `folder_missing`, not deleted, so re-pointing back restores everything | Prevents accidental data loss if the user picks the wrong folder by mistake |
| A-8.2 | View duplicate report | User opens Settings → Duplicates (US-6.3) | List of hash-matched groups shown, each with file paths | none (view-only, no delete action exists anywhere in-app) | none |
| A-8.3 | Prepare semantic search *(Phase 2, US-4.4)* | User clicks "Enable description search" | Model downloads once; embedding pass runs as a background job with its own progress UI (reusing the progress component from Section 2) | Embeddings written per photo once each; description search box (A-4.5) becomes enabled on completion | Interrupted mid-embedding → resumable, same pattern as A-2.4/A-2.5 |
| A-8.4 | Manual sync now | User clicks "Sync now" | Same as A-2.7 | none new | none |

---

## Review decisions (resolved)

1. **A-5.1** — Next/previous **loops** at the ends of a filtered set (last → first, first → last), rather than disabling the chevron.
2. **A-6.1** — Confirmed: tag matching is **case-insensitive dedup** ("Beach" reuses existing "beach").
3. **A-7.5** — Confirmed: album delete has **no undo needed**. Albums are a superficial grouping layer only — deleting one only removes `album_photos` membership rows; tags, favorites, and the photos themselves are completely unaffected. This reinforces the layer-0/layer-1 model: albums can never carry consequence for the underlying library.
