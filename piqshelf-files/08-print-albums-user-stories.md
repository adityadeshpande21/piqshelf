# Photo Manager — Print Albums (Stage 2) — User Stories

**Doc:** 08 · Stage 2 flow: Journeys → **Stories** → Layouts & Components → Actions → Impact → Structure
**Status:** Reviewed and approved (US-8.8 re-slot rule and US-9.3 low-resolution warning explicitly confirmed)
**Traceability:** US-x.y derives from Journey Jx (see `07-print-albums-user-journeys.md`)
**Phasing:** All stories are Stage 2 v1. Numbering continues from Stage 1 (US-1 … US-6).

---

## From J7 — Starting a print album

| ID | Story |
|----|-------|
| US-7.1 | As a user, I want to create a print album from one of my existing photo albums, so that my curated set becomes the photo pool for printing. |
| US-7.2 | As a user, I want to choose the paper size once per print album (A4 first; Letter, A5, 4×6, 5×7 as the library grows), so that every page prints on the same paper in one run. |
| US-7.3 | As a user, I want to pick each page's arrangement from a library of pre-defined layouts for my paper size — at least 8 for A4, covering 1 through 8 photos per page — so that I never design geometry, only fill it. |
| US-7.4 | As a user, I want the page canvas to be dimensionally faithful — every slot drawn in true proportion to the physical sheet — so that what I see is what the printer produces. |

## From J8 — Composing pages

| ID | Story |
|----|-------|
| US-8.1 | As a user, I want to fill an empty slot by picking a photo from the album tray, so that placing photos is always my explicit act (no auto-fill). |
| US-8.2 | As a user, I want to swap the photos in two filled slots, and separately replace a slot's photo with a different tray photo, so that rearranging is direct. |
| US-8.3 | As a user, I want to adjust how a photo sits in its slot — pan, zoom, rotate 90°, and toggle crop-to-fill vs. fit-with-border — so that no face or subject is ever clipped without my consent. |
| US-8.4 | As a user, I want deleting a placement to only empty the slot — never touching the photo, its tags, or the source album — so that composing is consequence-free. |
| US-8.5 | As a user, I want to add, duplicate, and delete pages, each page with its own layout, so that the album can mix a full-page photo with grid pages. |
| US-8.6 | As a user, I want to reorder pages by dragging them in a page rail, so that the album's sequence is mine to control. |
| US-8.7 | As a user, I want the tray to mark photos already placed somewhere in the print album, so that I can see at a glance what's still unused. |
| US-8.8 | As a user, I want to change a page's layout after filling it, with placed photos re-slotting in order and any overflow returning to the tray, so that changing my mind is cheap. |

## From J9 — Print day

| ID | Story |
|----|-------|
| US-9.1 | As a user, I want the app to render my print album into one multi-page PDF at exact physical page dimensions and full resolution, as a background job with visible progress, so that the app stays usable while the heavy work runs. |
| US-9.2 | As a user, I want a Print action that hands the finished PDF to my system's native print dialog — with a reminder to print at 100% / Actual Size — so that I print without leaving the app, while my printer's own dialog handles printer, copies, and paper. |
| US-9.3 | As a user, I want a pre-flight check before rendering that warns about empty slots and photos too low-resolution for their printed size, without ever blocking me, so that surprises are caught before paper and ink are spent. |
| US-9.4 | As a user, I want to save the PDF to a location of my choice as a first-class alternative to printing, so that the deliverable is always mine to keep, reprint, or share. |

## From J10 — Coming back to it

| ID | Story |
|----|-------|
| US-10.1 | As a user, I want every change to a print album saved automatically — no save button, ever — so that closing the app mid-arrangement loses nothing. |
| US-10.2 | As a user, I want print albums stored on the photos source alongside the index, so that they travel with the drive like the rest of my library. |
| US-10.3 | As a user, I want my arrangements to survive moving or renaming the underlying photo files (matched by content hash), so that folder reorganization never breaks a page. |
| US-10.4 | As a user, I want deleting a print album to require explicit confirmation and to remove only the pages and placements — never a photo, tag, favorite, or the source album — so that the destructive action is contained and deliberate. |

---

## Design-constraining decisions embedded in these stories

1. **US-7.4 / US-9.1 — Physical-unit geometry.** Templates and slots are defined in millimeters on the real sheet; DPI is a *derived consequence* (slot size ÷ source pixels), never a user choice. This constrains the template format and render pipeline from day one.
2. **US-8.4 / US-10.4 — Print albums are consequence-free.** A new entity referencing photos by stable id; no operation in it can reach a photo, tag, favorite, or album. Extends invariant AD-9 to a second curation layer.
3. **US-9.2 — The PDF is the deliverable; print is a hand-off.** The app's correctness responsibility ends at an exact-size PDF; the one OS-specific call ("open in print dialog") stays a thin, isolated seam.
4. **US-9.3 — Warn, never block.** Pre-flight is advisory. The app trusts the user with their own paper and ink.
5. **US-7.3 — The template library is a curated product asset**, not an algorithm: hand-authored per paper size, respecting printer-safe margins, with a defined floor (≥8 for A4, 1–8 photos).
6. **US-8.1 — No auto-fill.** Every placement is user-initiated; the app never guesses which photo goes where.

---

## Story count

20 stories total · all Stage 2 v1 · Stage 1 + Stage 2 cumulative: 44
