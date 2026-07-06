# Photo Manager — Print Albums (Stage 2) — Layouts & Components

**Doc:** 09 · Stage 2 flow: Journeys → Stories → **Layouts & Components** → Actions → Impact → Structure
**Status:** Reviewed and approved — review decisions folded in below
**Purpose:** The visual vocabulary Stage 2's Actions doc will operate on. Every screen and component maps back to a US-7…US-10 story. Reuses Stage 1 components wherever possible; new components are listed explicitly.

---

## Screen inventory

| Screen | Type | Primary stories served |
|---|---|---|
| Print albums list | List view (parallel to Albums view) | US-7.1, US-10.2, US-10.4 |
| New print album | One-shot modal | US-7.1, US-7.2 |
| Page canvas (editor) | Main view — canvas + page rail + tray | US-7.4, US-8.1–8.8, US-10.1 |
| Layout picker | Modal (on add page / change layout) | US-7.3, US-8.5, US-8.8 |
| Crop adjuster | Overlay on a filled slot | US-8.3 |
| Pre-flight & output | Modal sequence (check → render → print/save) | US-9.1–9.4 |
| Render progress | Reuses Stage 1 progress banner | US-9.1 |

## Navigation map (additions to Stage 1 map)

```
Sidebar ──> Print albums (new nav item, below Albums)
              └─> Print albums list ──> Page canvas (editor)
Album detail ──> "Create print album" action ──> New print album modal ──> Page canvas
Page canvas ──┬─> Layout picker (modal, per page)
              ├─> Crop adjuster (overlay, per slot)
              └─> Pre-flight & output (modal) ──> OS print dialog / OS save dialog
Render progress: the existing persistent banner; never a blocking route.
```

Two entry points by design: **from an album** ("Create print album" on album detail — the J7 moment) and **from the sidebar** (returning to work in progress — the J10 moment).

---

## Screen specs

### 1. Print albums list
- Card grid, same visual grammar as the Albums view: name, paper-size chip, page count, first-page thumbnail, last-edited time.
- "New print album" button (opens the modal below, asking first for a source album if not arrived from one).
- Card context actions: rename, delete. Delete uses the standard confirm dialog and states explicitly what is and isn't removed (US-10.4).

### 2. New print album (modal)
- Three fields, nothing else: source album (pre-filled when opened from album detail), name (defaults to the album's name), paper size (A4 default; Letter, A5, 4×6, 5×7 as the template library grows).
- Paper size is **fixed after creation** in v1 (per the doc 07 model decision) — the modal says so in one quiet line.
- Confirm → lands directly in the page canvas with page 1's layout picker open.

### 3. Page canvas (editor) — the core screen
- **Three regions:** page rail (pages overview), canvas (center), photo tray (album pool).
- **Canvas:** the current page drawn in true proportion to the physical sheet (US-7.4). Slots render as regions; an empty slot is a dashed outline with a "+"; a filled slot shows the cropped photo exactly as it will print. Non-printable margin is visually implied by the template geometry itself (templates already respect it), not drawn as chrome.
- **Header row:** print album name (inline-editable), paper-size chip (read-only), saved indicator (same idle/"Saved · just now" pattern as the sync status widget — US-10.1), and the primary "Print / Export" action which opens pre-flight.
- **Photo tray:** the seeding album's photos, reusing the Stage 1 photo tile grid. Each tile gains a small "placed" badge when the photo appears anywhere in this print album (US-8.7). The tray is read-only toward the album — no album edits happen here.
- **Slot interaction model:** tap an empty slot → tray enters pick mode, tapping a photo fills the slot (US-8.1). Tap a filled slot → a small action bar on the slot: **Adjust · Swap · Replace · Remove** (US-8.2–8.4). Swap asks for a second slot tap; Replace returns to tray pick mode; Remove empties the slot with no confirmation (it's non-destructive and instantly reversible by re-placing).

### 4. Page rail
- Miniature page thumbnails in album order; the open page is highlighted.
- Drag to reorder (US-8.6). A trailing "+" tile adds a page and opens the layout picker (US-8.5).
- Per-page context actions: duplicate (same layout, same placements — then swap), change layout, delete page. Page delete uses a lightweight confirm only when the page has placements.

### 5. Layout picker (modal)
- A grid of layout diagrams for the album's paper size — miniature slot geometry, labeled by photo count ("1 photo · full page", "4 photos · grid", "2 × 4×6"…). Floor per doc 07: ≥8 layouts for A4 covering counts 1–8.
- Opened on: new page, and "change layout" on an existing page. On change, the US-8.8 rule applies: placements re-slot in reading order; overflow returns to the tray; the modal warns inline when the new layout holds fewer photos than currently placed.

### 6. Crop adjuster (overlay)
- Appears over the slot in place, at true slot aspect: drag to pan, slider/pinch to zoom, a rotate-90° button, and a fill/fit toggle (US-8.3). Done/reset actions; every adjustment auto-saves like everything else.
- Fit-with-border renders the border in white (paper), shown honestly on the canvas.

### 7. Pre-flight & output (modal sequence)
- Step 1 — **Pre-flight report** (US-9.3): a plain list of warnings — "Page 3 has 2 empty slots", "Page 1, large slot: photo prints at ~140 DPI, may look soft" — with page-jump links. Advisory only; the primary action is always "Continue".
- Step 2 — **Render**: kicks off the full-resolution render as a background job on the existing progress banner (US-9.1); the modal can be dismissed and the job continues.
- Step 3 — **Output**: when the PDF is ready — "Print" (hands the PDF to the OS print dialog) and "Save PDF" (OS save dialog) side by side (US-9.2, US-9.4), with the one-line reminder: *"In the print dialog, choose 100% / Actual Size — not 'fit to page'."*
- Re-opening output without layout changes reuses the last rendered PDF — no re-render for a reprint.

---

## Component inventory

| Component | New/Reused | Used on | Notes |
|---|---|---|---|
| Photo tile (with placed badge) | Reused + badge variant | Photo tray | Same tile as library/album grids |
| Progress banner | Reused | Render job | Fourth data state: `rendering` |
| Confirm dialog | Reused | Print-album delete, page delete | Copy states blast radius explicitly |
| Saved indicator | Reused pattern | Canvas header | Same idle widget as sync status |
| Paper-size chip | New | List cards, canvas header | Read-only after creation |
| Slot | New | Canvas | Empty (dashed +) and filled states; hosts the action bar |
| Slot action bar | New | Filled slot | Adjust · Swap · Replace · Remove |
| Crop adjuster | New | Slot overlay | Pan / zoom / rotate-90° / fill-fit |
| Layout diagram | New | Layout picker, page rail thumbs | Pure geometry rendering of a template |
| Page rail item | New | Page rail | Thumbnail + drag handle + context menu |
| Pre-flight list | New | Pre-flight modal | Warning rows with page-jump links |

---

## Review decisions (resolved)

1. **Page rail — vertical, on the left.** Matches the app's sidebar grammar and suits mostly-portrait canvases.
2. **Cut guides — in v1.** A per-print-album toggle; renders hairline cut marks in the trim margins of multi-photo layouts at render time. Off by default.
3. **Same photo placed more than once — allowed.** The tray badge shows a placement count when >1 instead of a plain check.
