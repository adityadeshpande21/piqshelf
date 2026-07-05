# Photo Manager — User Journeys

**Doc:** 01 of 06 · Flow: **Journeys** → Stories → Scenarios → Actions → Impact → Code
**Status:** Reviewed and approved
**Persona:** Home user on a Mac, photos stored in a local folder
**App principles:** Free/open-source stack · runs locally, single click · originals are never modified · AI runs on-device

---

## Organization model (reviewed decision)

- **Layer 0 — Tags:** fine-grained, per-photo labels. Two sources: auto-generated (on-device AI) and manual. Users can correct or delete auto-tags; manual corrections win.
- **Layer 1 — Albums / Collections:** curated groupings that sit above tags.
- The layers are **not mutually exclusive**: a photo can carry any number of tags and belong to any number of albums.

---

## J1. First run — from empty app to living library

You download and double-click the app for the first time. You point it at your photos folder. The app begins scanning in the background while you're free to explore; photos appear progressively as they're indexed, with a visible progress indicator. Auto-tagging (scenes, faces, text-in-image) happens quietly during or after the scan.

**Success:** Within minutes of first launch you're browsing your library, and you never had to configure anything technical.

## J2. Everyday browsing

You open the app on a random evening. Your library appears instantly (no re-scan wait), newest photos first. You scroll the timeline, open a photo full-screen, flip through a few neighbors, and close the app.

**Success:** The app feels as fast and effortless as a native photo viewer; the "boring" journey works flawlessly every single time.

## J3. Hunting a specific photo

"Where's that photo from the Goa trip in 2022?" You open the app with a retrieval goal, apply filters — a date range, a place, a camera, a tag, or a combination — and narrow hundreds of thousands of photos to a scrollable handful within seconds.

**Success:** You find the photo in under a minute, without remembering which folder it lives in.

## J4. Finding by memory, not metadata *(Phase 2)*

You remember the photo, not its facts: "kids blowing bubbles in the garden." You type that description into a search box and the closest matches appear ranked.

**Success:** The photo you pictured in your head is on the first screen of results.

## J5. Curating and tagging

While browsing, you act on photos across both organization layers: add or fix tags (layer 0), review what the auto-tagger claimed ("this is not a beach, it's a desert"), mark favorites, and curate albums/collections (layer 1) such as "Anniversary 2024." Your work is saved to the app's index — original files are never modified.

**Success:** Over time the library gets *more* findable, and your manual effort compounds instead of evaporating.

## J6. Library grows, app keeps up

You dump 500 new photos from your phone into the folder. Next time the app runs (or on demand), it detects just the new files, indexes and auto-tags them in the background, and they simply appear — no re-scan of the whole library, no duplicate entries.

**Success:** Maintenance is invisible; you never "manage" the app, only your photos.

---

## Out of scope (reviewed decisions)

- **Deleting or modifying photo files** — the app is strictly read-only toward originals.
- **Duplicate cleanup actions** — duplicates are detected and flagged only (see J6 / US-6.3).
- **Videos** — excluded from v1.
- **Cloud, accounts, sync** — everything is local.
