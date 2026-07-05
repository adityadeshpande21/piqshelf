# Photo Manager — User Stories

**Doc:** 02 of 06 · Flow: Journeys → **Stories** → Scenarios → Actions → Impact → Code
**Status:** Draft — pending review
**Traceability:** US-x.y derives from Journey Jx (see `01-user-journeys.md`)
**Phasing:** All stories are Phase 1 unless marked *(Phase 2)*

---

## From J1 — First run

| ID | Story |
|----|-------|
| US-1.1 | As a user, I want to launch the app with a double-click and no installation steps, so that getting started requires zero technical setup. |
| US-1.2 | As a user, I want to select my photos folder through a simple picker, so that the app knows where my library lives. |
| US-1.3 | As a user, I want indexing to run in the background with visible progress (count done / remaining, time estimate), so that I know what's happening and can browse what's ready meanwhile. |
| US-1.4 | As a user, I want the app to auto-tag photos (scenes, objects, faces present, text in image) during indexing, so that my library is searchable without any manual effort. |
| US-1.5 | As a user, I want indexing to be safely interruptible — quit anytime, resume where it left off — so that a big first scan never has to complete in one sitting. |

## From J2 — Everyday browsing

| ID | Story |
|----|-------|
| US-2.1 | As a user, I want the app to open straight into my library, newest first, with no re-scan delay, so that browsing feels instant. |
| US-2.2 | As a user, I want to scroll a thumbnail grid smoothly even with 100k photos, so that the library never feels heavy. |
| US-2.3 | As a user, I want to open any photo full-size and flip to next/previous with keys or arrows, so that viewing feels like a native photo viewer. |
| US-2.4 | As a user, I want to see a photo's details (date, place, camera, tags, albums) alongside the full view, so that context is one glance away. |

## From J3 — Hunting a specific photo

| ID | Story |
|----|-------|
| US-3.1 | As a user, I want to filter by date range, so that I can jump to "summer 2022." |
| US-3.2 | As a user, I want to filter by place name (derived from GPS), so that I can find "Goa" without knowing coordinates. |
| US-3.3 | As a user, I want to filter by tag, camera, and file type, so that I can slice the library any way I remember it. |
| US-3.4 | As a user, I want to combine filters (place + date + tag) and see the result count update live, so that I can narrow to a handful fast. |
| US-3.5 | As a user, I want filtering to return results in under a couple of seconds at 100k photos, so that searching feels interactive, not batch. |

## From J4 — Finding by memory *(Phase 2)*

| ID | Story |
|----|-------|
| US-4.1 | As a user, I want to type a free-text description ("kids blowing bubbles in the garden") and get ranked visual matches, so that I can find photos the way I remember them. |
| US-4.2 | As a user, I want semantic search to work fully offline, so that my photos never leave my machine. |
| US-4.3 | As a user, I want to combine a description with filters (description + year), so that memory and metadata work together. |
| US-4.4 | As a user, I want a one-time "prepare semantic search" step with clear progress (model download once, then a long embedding pass), so that the cost is paid once and understood. |

## From J5 — Curating (tags = layer 0, albums = layer 1)

| ID | Story |
|----|-------|
| US-5.1 | As a user, I want to add and remove tags on a photo (and on a multi-selection), so that I can enrich the library in bulk. |
| US-5.2 | As a user, I want to correct or delete wrong auto-tags, and have the app remember my correction wins over the machine's guess, so that quality improves over time. |
| US-5.3 | As a user, I want to mark photos as favorites, so that the best ones are one filter away. |
| US-5.4 | As a user, I want to create albums and add photos to them (a photo can be in many albums), so that I can curate collections like "Anniversary 2024" above the tag layer. |
| US-5.5 | As a user, I want to browse by album as a first-class view, so that curated sets are as accessible as the timeline. |
| US-5.6 | As a user, I want all tags, favorites, and albums stored only in the app's index — never written into my photo files — so that originals stay untouched. |

## From J6 — Library grows

| ID | Story |
|----|-------|
| US-6.1 | As a user, I want new/changed/removed files detected automatically (on launch and on demand via a refresh button), so that the library stays in sync without full re-scans. |
| US-6.2 | As a user, I want newly added photos to be auto-tagged and *(Phase 2)* embedded as part of the same background sync, so that everything stays searchable with zero effort. |
| US-6.3 | As a user, I want duplicate files (same content, different path/name) flagged, so that I can see redundancy. Detection only — cleanup actions are out of scope. |
| US-6.4 | As a user, I want moved/renamed files to keep their tags, favorites, and album memberships (matched by content hash), so that reorganizing folders never loses my curation work. |

---

## Design-constraining decisions embedded in these stories

1. **US-6.4 — Content-hash identity.** Photos are identified by content hash, not path, so curation survives folder reorganization. This constrains the index schema from day one.
2. **US-5.6 — Index-only writes.** All user data (tags, favorites, albums) lives in the app's SQLite index; photo files are never written to.
3. **US-6.3 — Flag-only duplicates.** No deletion capability exists anywhere in the app.
4. **US-4.4 — Explicit Phase 2 onboarding.** The semantic-search preparation (one-time model download + embedding pass) is a user-facing feature, not a hidden technical step.

---

## Story count

24 stories total · 20 in Phase 1 · 4 in Phase 2 (US-4.1–4.4, plus the Phase 2 clause of US-6.2)
