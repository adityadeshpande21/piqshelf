# Photo Manager — UI Screen Specifications v2 (from concept mockup v2.1)

> Since 0.4.0 the screens are as described in `17-folders-events-and-tags.md`. This page is kept for history.

**Doc:** 14 · **v2 — supersedes v1** · Companion to doc 13 v2
**Status:** Draft — pending review
**Source:** `photo-manager-concept-v2.html` (Autumn Harvest · Verdana), plus the v1 transcriptions for screens the concept carries over unchanged (onboarding, indexing, settings, tag editor). Token names are doc 13 v2's.
**Global remap applied to every v1 value:** weights 500→400, 600/800→700; sizes 19→17.5, 13.5→13, 12.5→12, 24→22; palette per doc 13 v2 §2.1. Structure and measurements otherwise unchanged unless a section below says so.

---

## 0. Global frame

```
App window (--pm-app-bg)
└─ Row: SIDEBAR 212px │ CONTENT (flex, min-width 0, relative)
   Overlays (photo detail, tag editor, layout picker, pre-flight) cover CONTENT on
   --pm-overlay + backdrop blur 6px.
```

Placeholders in the mockup are gradients; the app renders thumbnails. Mockup grids at fixed counts become `auto-fill minmax` in implementation.

## 1. Sidebar

As v1 §1 with: brand logo = 26px accent-gradient square with shadow-accent, "Photos" 15/700; nav items 13/700; **active item = accent gradient bg + `--pm-on-accent` (navy) + shadow-accent**; new nav item **"Print albums"** (printer icon) directly under Albums — it is also the active item while the print editor is open; eyebrow "FAVORITES" 10.5/700 uppercase; sync card unchanged (dot = `--pm-ok` sage).

## 2. Onboarding & Indexing

As v1 §2 with remapped type: onboarding title 22/700; indexing title 17.5/700; both primary buttons 13/700. Structure, copy, progress geometry (340×7 track, radius 4) unchanged.

## 3. Library

As v1 §3 with: title 17.5/700; chips 12/700 pill 999 (active = accent-soft/accent-text/accent-border); tiles radius 9 with **hover-lift** (translateY −2px, shadow-card→lift); skeleton months use **shimmer** tiles at 0.55 opacity; disabled search unchanged.

**Selection mode (new, US-5.1):** Cmd/Ctrl-click a tile or "Select" ghost button in the header enters it. Selected tile = 2px `--pm-accent` inset ring + 12% navy scrim; Shift-click ranges. The filter chip row is replaced by the **bulk bar**:

```
[ 7 selected ]   [Tag] [Favorite] [Add to album]   ──spacer──   [✕ Clear]
   13/700          pm-btn-ghost ×3                                ghost
```

Tag → tag editor in bulk mode (§8). Favorite/Add-to-album apply to all selected. Esc or Clear exits; changing any filter clears the selection.

## 4. Albums

As v1 §4 with: covers radius 14 + shadow-card + hover-lift; name 13/700; count 11.5/400.

## 5. Print albums (list) — new

```
Header row: "Print albums" 17.5/700 · spacer · primary "＋ New print album"
Card grid: auto-fill minmax(190px,1fr), gap 18
└─ pm-card radius 14, padding 14, hover-lift
   ├─ Preview well: --pm-track, radius 10, padding 14, centered
   │    └─ pm-mini-page 74px paper thumb rendering page 1's layout (fills + dashed empties)
   ├─ Name — 13/700, mb 5
   └─ Meta row 11/700 muted: [A4 paper-chip] · "4 pages" · "Edited 2 h ago"
        paper-chip: 10.5/700, 2×8, radius 6, accent-soft/accent-text
```

Card click → editor. Context: rename / delete (confirm states blast radius, A-9.5). Empty state: "No print albums yet" + "Start one from any album."

## 6. Print editor — new

```
HEADER (52px, border-bottom, padding 14×20):
  [‹ back 30×30 ghost] "Anniversary 2024" 15/700 · [A4 · portrait paper-chip] ·
  saved indicator (6px ok-dot + "Saved" 11/700 muted) · spacer ·
  ghost "Change layout" (acts on the open page) · primary "🖨 Print / Export"
BODY — three panes, each its own scroll:
  RAIL 92px, --pm-sidebar-bg, border-right, items centered gap 14:
    pm-rail-page 54px: paper mini-thumb (true aspect, slot fills/empties), 2px accent
    border when active; micro page number below (accent-text when active);
    trailing pm-rail-add dashed ＋. Drag = reorder (A-10.4); context = duplicate /
    change layout / delete (A-10.3/10.2/10.5).
  CANVAS flex, radial backdrop (--pm-bg → --pm-app-bg), centered:
    pm-sheet: height min(100%, 620px), aspect 1/√2, --pm-paper (BOTH themes),
    radius 4, shadow-paper; padding & slot gaps from the template's mm values.
    Filled slot: image cover; hover reveals glass action pill (Adjust · Swap ·
    Replace · Remove — A-11.5/11.2/11.3/11.4); optional DPI chip bottom-left
    ("≈ 140 DPI", 10/700, cream bg — shown when derived DPI < 150).
    Empty slot: 1.5px dashed, ＋ icon + "Add photo" 11/700; hover accent tint;
    click → tray pick mode (A-11.1).
    Caption under sheet: "Page 2 of 4 · Grid — 4 photos" 12/400 muted.
  TRAY 252px, border-left:
    Header: album name 13/700 + "58 photos · 9 placed" 11.5/400 muted.
    3-col grid gap 7 of pm-tray-tile (radius 7, hover scale 1.05); placed badge =
    16px accent pill top-right with ✓, or the count when placed more than once.
```

## 7. Layout picker (modal) — new

```
pm-panel 560px: title "Page layout" 15/700 + close ·
sub "A4 portrait · pick an arrangement for page N" 12/400 muted
Grid 4-col gap 12 of layout diagrams: paper mini (aspect 1/√2, padding 9, slot
blocks in --pm-skeleton), 2px border, accent border when current; label below
10.5/700 muted: "1 · Full page", "2 · Two 4×6", "2 · Pair", "3 · Hero + two",
"4 · Grid", "5 · Hero + four", "6 · Grid", "8 · Wallets"   (the ≥8 A4 floor)
Note 11.5/400: "Photos already on this page re-place in order; any that don't fit
go back to the tray." (US-8.8)
Footer: ghost Cancel · primary "Use layout"
```

## 8. Tag editor (modal) — bulk & single

As v1 §7 with remapped type (title 15/700; chips 12/700; partial chips = alt palette + dashed border, "family (2/3)", tooltip). Reached from: photo-detail action bar (single) and the bulk bar (§3). Apply = one transaction (A-6.4).

## 9. Pre-flight & output (modal, two steps) — new

```
STEP 1 — "Ready to print?"  sub: "Two things worth a look — nothing here stops you."
  pm-warn-row ×n: accent-soft icon square 30px + title 13/700 + sub 11.5/400 +
  [Go to page] jump pill (12/700, accent-soft). Rows: empty slots per page;
  placements below 150 DPI; missing/error photos.
  ☐ "Include cut marks for multi-photo pages"  (12/700; accent checkbox)
  Footer: ghost Back · primary Continue   (zero warnings → step skipped)
STEP 2 — "Your pages are ready"  sub: "Rendered at full resolution, exact physical size."
  PDF card: 44px accent-soft file icon · "anniversary-2024.pdf" 13/700 ·
  "4 pages · A4 · 38 MB" 11.5 muted
  Reminder strip (accent-soft, radius 10): "In the print dialog, choose 100% /
  Actual size — not 'Fit to page' — so your photos print at true size."
  Footer: ghost "Save PDF…" · primary "🖨 Print…"  (A-12.3/12.4)
```

Between the steps the render runs on the existing `pm-banner`; the modal is dismissable meanwhile.

## 10. Photo detail & Settings

Photo detail as v1 §6 with: dialog radius 16; **actions become a floating `pm-action-pill`** centered at bottom 20 (Favorite = favorite-soft/gold segment with filled heart when on) — replacing v1's three separate buttons; chevrons in circular hover targets; meta panel 236px unchanged. Settings as v1 §5, remapped type only.

---

## 11. Decisions this concept introduces (supersede earlier docs where named)

1. **Cut guides moved to pre-flight** as a checkbox at output time (still persisted per print album). Supersedes A-12.5's settings-toggle placement; behavior and fingerprint invalidation unchanged.
2. **"Change layout" lives in the editor header** for the open page; the rail context menu also retains it. Supersedes doc 09 §4's context-menu-only placement.
3. **`--pm-on-accent` is navy in both themes** — text on apricot is always `#202C39`.
4. **Favorite = harvest gold**, sync/OK = sage; red and green are gone from the app (palette-driven; replaces v1's red favorite / green ok).
5. **Verdana, weights 400/700 only**; no font assets ship at all.
6. v1 §8 reconciliations (212px sidebar, 236px panel, solid-accent active nav, neutral album chips, alt = system chips, tile-badge drop-shadow) are final and folded in throughout.

---

## Open questions for review

1. **Selection-mode entry** — is Cmd/Ctrl-click + a visible "Select" button the right pair, or do you want checkbox-on-hover tiles as well?
2. **Favorite as gold** — the palette has no red; confirm gold hearts (it reads "starred"), or reserve `#F2D492` and re-introduce a red outside the palette for favorites only.
3. **v1 chevron question (final call):** at the ends of a filtered set, prev/next **disable** — confirm so it can leave the open list for good.
