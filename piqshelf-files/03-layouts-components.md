# Photo Manager — Layouts & Components

> Since 0.4.0 the screens are as described in `17-folders-events-and-tags.md`. This page is kept for history.

**Doc:** 03 of 06 · Flow: Journeys → Stories → **Layouts & Components** → Actions → Impact → Code
**Status:** Draft — pending review
**Purpose:** The visual vocabulary that Step 4 (Actions) will operate on. Every component here maps back to one or more user stories.

---

## Screen inventory

| Screen | Type | Primary stories served |
|---|---|---|
| Onboarding / folder picker | One-time / re-triggerable modal | US-1.1, US-1.2 |
| Indexing / sync progress | Non-blocking banner or modal | US-1.3, US-1.5, US-6.1 |
| Library grid (home) | Main view | US-2.1, US-2.2, US-3.1–3.5 |
| Filter panel | Attached to grid (chips + dropdowns) | US-3.1–3.5, US-4.3 |
| Description search box | Attached to grid header | US-4.1, US-4.2, US-4.3 *(Phase 2)* |
| Photo detail / lightbox | Overlay / full view | US-2.3, US-2.4, US-5.1, US-5.3 |
| Tag editor | Panel (in detail view) or modal (bulk, from grid) | US-5.1, US-5.2 |
| Albums view | List + album detail (grid reused) | US-5.4, US-5.5 |
| Settings / sync status | Standalone screen | US-6.1–6.4, US-4.4 |

## Navigation map

```
Onboarding (first run only)
  └─> Library grid (home) ──┬─> Photo detail (lightbox)
                             │      └─> Tag editor (panel)
                             ├─> Filter panel (inline, not a separate route)
                             ├─> Albums view ──> Album detail (grid, reused)
                             └─> Settings
Indexing/sync progress: a persistent banner reachable from every screen, never a blocking route.
```

---

## Screen specs

### 1. Onboarding / folder picker
- Triggered on first run, and re-openable from Settings ("change photos folder").
- Single centered panel: folder picker button, short one-line explanation, no other choices. No account creation, no config — honors US-1.1.
- On confirm → transitions directly into the indexing screen.

### 2. Indexing / sync progress
- **Never blocks browsing** — this is the most important layout rule on this screen (US-1.3, US-1.5).
- States: `scanning` (initial full scan), `syncing` (incremental, US-6.1), `paused`, `idle` (collapses to a small icon in the header).
- Components: icon badge, headline, one-line status text, progress bar, count + time-remaining text, Pause/Resume, "Browse library" primary action.
- Interruption is a first-class state, not an error — resuming shows the same UI with an updated count, never a restart.

### 3. Library grid (home)
- Header row: title, description-search box (Phase 2, visually present but disabled until embeddings are ready — see US-4.4), Sync button, Settings icon.
- Filter chip row: Date range, Place, Tag, Camera — each opens a small dropdown; multiple can be active at once (US-3.4). Live result count sits at the row's end (US-3.5).
- Grid body: grouped by month/year headers, `repeat(auto-fit, minmax(...))` responsive columns, virtualized for US-2.2. A favorite photo shows a small heart badge in-corner; no other overlay clutters the thumbnail.
- Empty/loading states: skeleton tiles (dimmed, no data) rather than spinners, so partially-indexed months don't look broken.

### 4. Filter panel
- Not a separate screen — lives as chip+dropdown controls attached to the grid header (see mockup). Each dropdown is scoped to one facet (date / place / tag / camera) to keep the interaction simple and combinable.
- Clearing one chip re-runs the query with the rest still applied.

### 5. Photo detail / lightbox
- Two-column layout: image (with prev/next chevrons, US-2.3) on the left, a fixed-width metadata panel on the right (US-2.4).
- Metadata panel shows, top to bottom: taken date/time, place, camera — then **Tags** (layer 0) and **Albums** (layer 1) as two visually separate labeled sections, each independently editable. This physically encodes the two-layer organization model from the journeys doc.
- Action bar under the image: Favorite, Edit tags, Add to album — all reversible, none touch the original file (US-5.6).

### 6. Tag editor
- Inline chip-add in the detail panel for single-photo edits (US-5.1).
- A modal variant is used for multi-select bulk tagging from the grid (US-5.1's "multi-selection" clause) and for reviewing/correcting auto-tags in batch (US-5.2). Auto-tags and manual tags are visually identical once saved — the distinction is provenance, not appearance, since a user correction should look like "the truth," not a second-class edit.

### 7. Albums view
- A list screen (album name, cover thumbnail, photo count) plus an album detail view that reuses the library grid component filtered to that album's members (US-5.5) — no separate grid implementation needed.
- "Create album" and "add photo(s) to album" are the only write actions here; no nested albums in v1.

### 8. Settings / sync status
- Photos folder path + "change folder," manual "sync now" (US-6.1), duplicate report (US-6.3, view-only), and the Phase 2 "prepare semantic search" action with its own progress state (US-4.4).

---

## Component inventory

| Component | Used on | Notes |
|---|---|---|
| Filter chip (with dropdown) | Library grid | Combinable, one per facet |
| Photo tile | Grid, album detail | Aspect-ratio square, favorite badge overlay |
| Month/year group header | Grid | Sticky-feeling section label, not sticky-positioned |
| Progress banner/panel | Indexing, sync, Phase 2 embedding prep | Same component, three data states |
| Metadata panel | Photo detail | Fixed width, two labeled sub-sections (Tags / Albums) |
| Tag chip | Detail panel, tag editor, filter dropdown | Same visual chip everywhere tags appear |
| Album chip / card | Detail panel, albums list | Card variant adds cover thumbnail + count |
| Action bar | Photo detail | Favorite / Edit tags / Add to album |
| Empty-state skeleton tile | Grid (unindexed regions) | Replaces spinners for partially-loaded views |

---

## Open questions for review

1. Should the **description search box** be hidden entirely until Phase 2 ships, or shown-but-disabled (as mocked) to set expectation early?
2. **Tag editor**: confirm inline-chip-add (as shown) is enough for Phase 1, or do you want a dedicated full tag-management screen (rename/merge tags) sooner?
3. **Albums**: confirm no nesting and no reordering-within-album requirements for v1 — anything beyond "a named bucket of photos" belongs in a later phase.
