# Photo Manager — Print Albums (Stage 2) — Project Structure

**Doc:** 12 · Stage 2 flow: Journeys → Stories → Layouts & Components → Actions → Impact → **Structure**
**Status:** Draft — pending review
**Principle:** Unchanged from doc 06 — separated by concern, dependencies flow inward. Stage 2 is measured against one bar: **no Stage 1 module gets rewritten; new code slots into existing seams.** This doc shows that it does.

---

## Version deltas (additions to the doc 06 pin table)

| Component | Pin | Why |
|---|---|---|
| **PDF library** — `reportlab` *or* `fpdf2` | pin at install, lock in `uv.lock` | Exact-size pages in physical units, embedded JPEG, vector hairlines (cut guides), multi-page streaming. Both are free/open-source and capable; **choose during the Stage 2a skeleton** (same pattern as the doc 06 EXIF decision) — the choice is isolated inside `printing/renderer` and changes nothing else. |
| *(no other new dependencies)* | — | Pillow (compose/crop) and pillow-heif (full-res HEIC decode) are already pinned; the renderer reuses the exact decode stack the thumbnailer uses. |

The macOS print-dialog hand-off needs **no new pinned dependency**: either `pyobjc` AppKit (already a Phase 2 pin) for a true in-place print panel, or the zero-dependency fallback of opening the PDF in the system viewer. Mechanism decided at skeleton build; the interface is fixed now (below).

---

## Layout deltas (additions to the doc 06 tree)

```
src/photomanager/
├── domain/          # + PrintAlbum, PrintPage, Placement, Slot; FitMode enum; JobKind += RENDER
├── data/            # + print_repository.py (PrintAlbumRepository); migration vN+1 (3 tables, additive)
├── printing/        # NEW package — Stage 2's counterpart to indexing/
│   ├── templates.py       # loads + validates template assets; the registry the whole app queries
│   ├── assets/            # the template library: one JSON per template — id, paper, label, slots in mm
│   ├── preflight.py       # pure arithmetic: empty slots, derived DPI vs 150, missing/error photos
│   ├── renderer.py        # page-by-page compose (Pillow) -> streaming PDF; fingerprint; resumable
│   └── fingerprint.py     # state hash over paper/cut_guides/pages/templates/placements/transforms
├── system/          # + print_handoff.py — the ONE OS-specific call: open_print_dialog(pdf_path)
├── services/        # + print_service.py — the use-case surface the UI calls (list below)
└── ui/
    ├── pages/       # + print_albums.py (list), print_canvas.py (editor)
    └── components/  # + slot, slot_action_bar, crop_adjuster, layout_diagram,
                     #   page_rail_item, preflight_list, paper_chip
```

Untouched: `config`, `indexing`, `search`, `ai`. The progress banner gains a fourth state string; that is the entire footprint on existing components.

---

## Layer responsibilities (new modules)

**`printing/`** — Stage 2's core logic, structurally parallel to `indexing/`: pure, headless, testable with no UI and no printer. `templates` owns the asset registry and enforces invariant 7 (immutable template ids — a CI check fails the build if a shipped template's geometry differs from its released form). `preflight` is pure functions over `domain` objects — no I/O. `renderer` is the only module in the app that decodes originals at full resolution outside the thumbnailer; it composes one page at a time in millimeter space (invariant 8: pixels exist only in here), streams into the PDF, persists a page cursor (invariant 9), and emits progress to the existing `job_runner`. Writes nothing but the PDF file and the fingerprint.

**`system/print_handoff`** — a two-function interface (`open_print_dialog(path)`, `is_available()`) hiding the single OS-specific call. Mac implementation first; `is_available() == False` simply means the output modal shows Save PDF alone — print-from-app is a convenience layer, never load-bearing (US-9.4 is the guaranteed path).

**`data/print_repository`** — the only SQL for the three new tables, returning `domain` objects, enforcing the downward-only cascade (invariant 6) exactly as `AlbumRepository` does for AD-9.

**`services/print_service`** — the use-case surface, indicative signatures:

```
create_print_album(source_album_id, name, paper_size) -> PrintAlbum
add_page(album_id, template_id) / set_layout(page_id, template_id)   # US-8.8 re-slot inside
duplicate_page(page_id) / delete_page(page_id) / reorder_pages(album_id, order)
place(page_id, slot, photo_id) / swap(placement_a, placement_b)      # swap resets both transforms
replace(placement_id, photo_id) / remove(placement_id)
adjust(placement_id, transform)
preflight(album_id) -> PreflightReport
render(album_id) -> job handle          # skips when fingerprint matches
print_pdf(album_id) / save_pdf(album_id, dest_path)
delete_print_album(album_id)
```

---

## Dependency rule (unchanged, extended)

```
ui ──> services ──> { indexing, search, ai, printing, system, data } ──> domain
                                                         data ──────────> domain
config importable by all;  domain imports nothing internal
```

`printing` joins the middle tier as a sibling of `indexing`. It may import `data` and `domain`; it may not import `ui` or `services`. The existing import-linter rule extends with one line.

---

## How Stage 2 phases onto this structure

- **Stage 2a (walking skeleton):** `domain` entities, the additive migration + `print_repository`, `templates` with ~3 A4 assets, `print_service` create/add-page/place/remove, the canvas page with fill + remove only, `renderer` for a single page → exact-size PDF → Save. Proves the spine end-to-end: mm-true canvas → mm-true PDF.
- **Stage 2b (full editing):** swap/replace/adjust/duplicate/reorder, page rail interactions, the full ≥8-template A4 library, tray placed-badges, US-8.8 layout change.
- **Stage 2c (output polish):** preflight, fingerprint caching, cut guides, `print_handoff`, blank-slot-and-report rendering, the A-7.5 confirmation-copy touch-up.

No stage rewrites a predecessor; each fills declared seams — the same discipline as Phase 1a/1b/2.

---

## Open items (decided at skeleton build, pattern of doc 06 decision 3)

1. **PDF library** — `reportlab` vs `fpdf2`; isolated inside `renderer`, settle empirically on exact-size fidelity and hairline support.
2. **Print-dialog mechanism on macOS** — pyobjc print panel vs open-in-viewer fallback; isolated inside `print_handoff`, interface already fixed.
