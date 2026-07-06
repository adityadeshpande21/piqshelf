# Photo Manager — Print Albums (Stage 2) — Actions

**Doc:** 10 · Stage 2 flow: Journeys → Stories → Layouts & Components → **Actions** → Impact → Structure
**Status:** Reviewed and approved — review decisions folded in below
**Granularity note:** Each row is a single user-triggered interaction: trigger, system response, resulting data/state change, edge cases. Traceable to the story (US-x.y) and screen (`09-print-albums-layouts-components.md`) it implements. Numbering continues from Stage 1 (A-1…A-8).

**Defaults locked in from the layouts review:**
1. Page rail is vertical-left; layout picker is a modal; crop adjuster is an in-place overlay.
2. New pages start with empty slots — no auto-fill (US-8.1).
3. Pre-flight warns, never blocks (US-9.3).
4. Paper size is fixed at print-album creation.
5. Cut guides are a per-print-album toggle, off by default, in v1.
6. The same photo may be placed multiple times; the tray badge shows a count when >1.
7. Every action below auto-commits — there is no save action anywhere (US-10.1).

---

## 9. Print albums — list & lifecycle

| # | Action | Trigger | System response | Data/state change | Edge cases |
|---|---|---|---|---|---|
| A-9.1 | Create print album from an album | "Create print album" on album detail | New-print-album modal, source pre-filled; on confirm → page canvas opens with page 1's layout picker | `print_album` row created (name, source album id, paper size); one empty `page` row | Source album empty → modal allows creation but canvas shows an empty tray with a "this album has no photos" note |
| A-9.2 | Create from the print-albums list | "New print album" button | Same modal, plus a source-album picker as the first field | Same as A-9.1 | No albums exist yet → button disabled with hint "create an album first" |
| A-9.3 | Open print album | Click a card in the list | Page canvas opens at page 1 (or last-viewed page) | none | Source disconnected → standard "reconnect your source" state, same as everywhere |
| A-9.4 | Rename print album | Inline edit on card or canvas header | Name updated | `print_album.name` updated | Duplicate names allowed (id-keyed), soft warning — same rule as A-7.1 |
| A-9.5 | Delete print album | Card context action → confirm dialog | Confirm copy states blast radius: "removes this print album's pages and arrangements; your photos and the source album are not affected" | `print_album` deleted; `page` and `placement` rows cascade; **photos, tags, albums untouched** | Cached rendered PDF for this album is deleted too |

## 10. Pages

| # | Action | Trigger | System response | Data/state change | Edge cases |
|---|---|---|---|---|---|
| A-10.1 | Add page | "+" tile at end of rail | Layout picker opens; on pick, new page appended with empty slots | `page` row (template id, position) | Cancel picker → no page created |
| A-10.2 | Change a page's layout | "Change layout" in page context menu | Picker opens; on pick, placements re-slot in reading order (US-8.8); if new layout has fewer slots, picker warns inline before confirm | `page.template_id` updated; `placement.slot_index` remapped; overflow placements deleted (photos return to tray implicitly) | Overflow crop transforms are lost with their placements — the inline warning says so |
| A-10.3 | Duplicate page | Page context menu | Copy inserted after original: same layout, same placements, same crops | New `page` + copied `placement` rows | Placement counts on tray badges increase accordingly |
| A-10.4 | Reorder pages | Drag a rail item | Rail and PDF page order update live | `page.position` values updated | none |
| A-10.5 | Delete page | Page context menu | Lightweight confirm **only if the page has placements**; empty page deletes silently | `page` deleted; its `placement` rows cascade | Deleting the only page leaves a zero-page album; rail shows just the "+" tile |

## 11. Placements (slots)

| # | Action | Trigger | System response | Data/state change | Edge cases |
|---|---|---|---|---|---|
| A-11.1 | Fill an empty slot | Tap slot → tray enters pick mode → tap a photo | Photo placed, default crop-to-fill centered; tray badge updates | `placement` row (page, slot index, photo id, default transform) | Tapping outside / Esc exits pick mode with no change |
| A-11.2 | Swap two filled slots | "Swap" on slot action bar → tap second filled slot | Photos exchange slots; **each keeps its own crop transform reset to default** (slot aspects differ) | Two `placement.photo_id` values exchanged; transforms reset | Second tap on an empty slot = move instead of swap; second tap outside cancels |
| A-11.3 | Replace a slot's photo | "Replace" on slot action bar → tray pick | New photo replaces old in the same slot, default transform | `placement.photo_id` updated; transform reset | none |
| A-11.4 | Remove a placement | "Remove" on slot action bar | Slot empties instantly, no confirmation (non-destructive, re-placeable) | `placement` row deleted | Photo, tags, source album untouched — structurally, per the AD-9 extension |
| A-11.5 | Adjust crop | "Adjust" on slot action bar | Overlay opens at true slot aspect: pan (drag), zoom, rotate 90°, fill/fit toggle, reset | `placement` transform fields updated on Done | Fit-with-border renders white paper border honestly on canvas and in the PDF |

## 12. Output — pre-flight, render, print, save

| # | Action | Trigger | System response | Data/state change | Edge cases |
|---|---|---|---|---|---|
| A-12.1 | Open pre-flight | "Print / Export" in canvas header | Warning list computed: empty slots per page; placements whose derived DPI falls below threshold; placements whose photo is `missing`/`error`. Page-jump links on each row. Primary action always "Continue" | none (advisory) | Zero warnings → step is skipped straight to A-12.2 |
| A-12.2 | Render PDF | "Continue" from pre-flight | Full-res render runs as a background job (existing banner, `rendering` state): per page, decode originals, apply stored crops, compose at exact physical size; pages appended to one PDF | PDF written under the print album's data dir; render fingerprint stored | **Unchanged album since last render → skip render, reuse cached PDF.** Source disconnected mid-render → job pauses, resumes on reconnect (invariant 3). Disk full → job fails with plain message, partial file removed |
| A-12.3 | Print | "Print" once PDF is ready | PDF handed to the native OS print dialog; the modal shows the one-line "print at 100% / Actual Size" reminder | none | OS hand-off unavailable/fails → "Save PDF" is presented as the fallback (US-9.4) |
| A-12.4 | Save PDF | "Save PDF" once ready | OS save dialog; file copied to the chosen location | none (the internal cached copy remains for reprints) | none |
| A-12.5 | Toggle cut guides | Per-print-album setting | Hairline cut marks rendered in trim margins of multi-photo layouts on next render | `print_album.cut_guides` flag; **render fingerprint invalidated** | Single full-page layouts render no marks regardless of the flag |

---

## Review decisions (resolved)

1. **Placements survive source-album edits — confirmed.** Removing a photo from the source album never clears its placements; the print album references the photo by id, and album edits cannot reach into print albums (symmetric with AD-9). The tray simply stops offering that photo.
2. **Low-DPI warning threshold — 150 DPI.** A single threshold: pre-flight warns when a placement's derived resolution falls below 150 DPI ("will look soft"). No second tier.
3. **Swap resets both crop transforms — confirmed.** Transforms are slot-shape-specific; a swap always resets both placements to default crop-to-fill, uniformly, regardless of slot aspects.
