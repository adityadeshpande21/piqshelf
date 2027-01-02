# Photo Manager — UI Design System & Styling Guide v2 (for Claude Code)

> Since 0.4.0 the screens are as described in `17-folders-events-and-tags.md`. This page is kept for history.

**Doc:** 13 · **v2 — supersedes v1** · Applies to all `ui/` work, Stage 1 rebuild and Stage 2
**Status:** Draft — pending review
**Source of truth:** the approved concept mockup `photo-manager-concept-v2.html` (Autumn Harvest palette · Verdana). When this doc and that mockup disagree, the mockup wins.
**Changed from v1:** palette → Autumn Harvest (5 hex anchors); font → Verdana (system, two weights); elevation/motion vocabulary extended to the concept-v2 treatments; components extended for print albums, selection mode, and bulk tagging; v1's reconciliation items folded in as final values.

---

## Part 0 — Why this doc is shaped this way (for the human reviewer)

Unchanged from v1: a closed vocabulary (every usable value is in a table; absent = forbidden), named patterns, one canonical example per pattern, wrong→right pairs, and a mechanical self-check. The model never invents a color, size, weight, or shadow.

---

## Part 1 — Delivery mechanism

All theming lives in **`ui/theme.py`**, applied once at startup:

1. **Tokens as CSS variables** in `@layer theme` — light on `:root`, dark under `.dark-mode`.
2. **Named component classes** (Part 4) in `@layer components` via `ui.add_css` — NiceGUI ≥3 requires custom CSS inside a `@layer` to win against Quasar/Tailwind.
3. **Element defaults** via `default_props`/`default_classes` (`unelevated no-caps` buttons → `pm-btn`; `outlined dense` inputs; dialog/menu content → `pm-panel`) and `app.colors(primary='#F29559')` so stray Quasar coloring lands on brand.
4. **Font: nothing to load.** Verdana ships with every OS — no `@font-face`, no bundled files, no CDN. The offline-font problem from v1 is gone by construction. Stack: `Verdana, Geneva, Tahoma, sans-serif`.

---

## Part 2 — Tokens (closed vocabulary)

### 2.0 The five anchors — Autumn Harvest

Every color token below is one of these anchors or a stated tint/shade of one. Nothing outside this family exists in the app.

| Anchor | Hex | Role in the system |
|---|---|---|
| Navy | `#202C39` | Dark backgrounds; **text on light**; **text on accent (both modes)** |
| Slate | `#283845` | Dark-mode surfaces; secondary text family |
| Sage | `#B8B08D` | Calm/OK semantics (sync), system/derived chips |
| Cream | `#F2D492` | Light backgrounds family; favorites (gold); cautions |
| Apricot | `#F29559` | The accent — primary actions, active states, progress |

### 2.1 Color tokens

| Token | Light | Dark | Use for |
|---|---|---|---|
| `--pm-app-bg` | `#EDE5CE` | `#18212B` | Window background |
| `--pm-bg` | `#FAF6EA` | `#202C39` | Main content background |
| `--pm-sidebar-bg` | `#F1EAD5` | `#1C2632` | Sidebar, page rail |
| `--pm-surface` | `#FFFDF6` | `#283845` | Cards, inputs, panels |
| `--pm-border` | `#DFD6BA` | `#3A4E5F` | All borders/dividers |
| `--pm-text` | `#202C39` | `#F4EEDD` | Primary text |
| `--pm-text-secondary` | `#44556A` | `#CDC9B8` | Secondary text |
| `--pm-text-muted` | `#8A93A0` | `#8E99A5` | Hints, counts, timestamps |
| `--pm-accent` | `#F29559` | `#F29559` | Primary actions, active nav, progress fill |
| `--pm-accent-hi` | `#F6A873` | `#F6A873` | Top stop of accent gradients |
| `--pm-accent-soft` | `#FBE3CF` | `#4E3A28` | Active-filter chips, soft accents, warning icons |
| `--pm-accent-text` | `#A85B22` | `#F8C79E` | Text on accent-soft |
| `--pm-on-accent` | `#202C39` | `#202C39` | Text/icons on accent — **navy in both modes** |
| `--pm-favorite` | `#B58A1F` | `#F2D492` | Favorite hearts/buttons (harvest gold) |
| `--pm-favorite-soft` | `#F7ECC9` | `#453D26` | Favorite chip/button background |
| `--pm-alt-bg` | `#E8E4CF` | `#39402F` | System/derived chips ("2 faces"), partial-selection chips |
| `--pm-alt-text` | `#6E6845` | `#C6BE97` | Text on alt-bg |
| `--pm-ok` | `#8F8A61` | `#B8B08D` | Sync/success dots (sage) |
| `--pm-track` | `#EFE8D2` | `#243342` | Progress tracks, disabled input bg |
| `--pm-skeleton` | `#E6DDC2` | `#2E4050` | Skeleton tiles |
| `--pm-overlay` | `rgba(32,44,57,.45)` | `rgba(12,18,24,.6)` | Scrims (always with backdrop blur, §2.3) |
| `--pm-paper` | `#FDFBF4` | `#FBF8EE` | **Print canvas & page thumbnails — near-constant in both modes: paper is a physical object** |
| `--pm-dpi-warn bg/text` | `#F2D492` / `#5C4A1C` | same | DPI chips on canvas slots only |

Semantics: **no red, no green, no blue anywhere** — OK = sage, warning = cream/apricot-soft, favorite = gold, destructive = accent + confirmation copy. Album chips are neutral (`--pm-surface` + border); the alt palette marks *system-derived* information, per the v1 §8 ruling.

### 2.2 Type scale — Verdana

Verdana exists in exactly **two weights: 400 and 700. No other weight may appear** (500/600/800 silently fake-bold and must not be written). Verdana runs wide with a tall x-height, so sizes are one notch tighter than v1:

| Name | Size / weight | Use |
|---|---|---|
| `display` | 22px / 700 | Onboarding title only |
| `title` | 17.5px / 700, letter-spacing −0.01em | One per screen |
| `heading` | 15px / 700 | Dialog titles, editor album name |
| `body-strong` | 13px / 700 | Buttons, item names, nav labels |
| `body` | 13px / 400 | Default text |
| `label` | 12px / 700 | Chips, counts, field labels, small buttons |
| `caption` | 11.5px / 400 | Timestamps, hints, sub-lines |
| `micro` | 10.5px / 700, uppercase, ls 0.05em | Eyebrows, page numbers, badges |

Line-height 1.45 prose / 1.2 labels. Monospace (`ui-monospace, monospace`) only for file paths.

### 2.3 Radius, spacing, elevation, motion

| Scale | Values / rules |
|---|---|
| Radius | 8 (inputs, small) · 9 (buttons, tiles, nav) · 10–12 (cards) · 14 (large cards, print-album cards) · 16 (dialogs, app frame) · 999 (chips, pills, badges) |
| Spacing | 4 / 7 / 10 / 14 / 18 / 22 / 26; photo-grid gap 7, card-grid gap 18, screen padding 22×26 |
| Borders | `1px solid var(--pm-border)` only |
| Elevation (the complete set) | `--shadow-card` (resting cards) · `--shadow-lift` (hover) · `--shadow-window` (dialogs/lightbox) · `--shadow-accent` (primary hover, active nav, logo) · `--shadow-paper` (the print sheet) · glyph `drop-shadow(0 1px 2px rgba(0,0,0,.35))` (tile badges only). Values as in the mockup; **no sixth shadow exists** |
| Motion | interactive tint/border 0.12s · hover-lift `translateY(-2px)` + shadow-card→lift 0.14s · panels 0.18s · skeleton shimmer 1.8s loop · nothing else, nothing >0.2s except shimmer · `prefers-reduced-motion` disables all |
| Modern treatments (sanctioned, exhaustive) | primary button & active nav = vertical gradient `accent-hi → accent` · overlays = `--pm-overlay` **+ `backdrop-filter: blur(6px)`** · slot action bar = dark glass pill (`rgba(32,44,57,.65)` + blur 8px) · skeletons shimmer, never pulse |

---

## Part 3 — Layout grammar

Unchanged structure from v1 with final values: **sidebar 212px**; content pads 22×26; header row = title + spacer + controls over a full-width bottom border; **one scroll container per screen**; composition = `ui.row`/`ui.column`/auto-fill-minmax grids only; tiles `aspect-ratio: 1`.

Screen-type recipes: grid screen · list/card screen · lightbox (max-width 1100, radius 16, meta panel **236px**) · settings (max-width 560) · **print editor**: header (52px) → three columns: rail 92px (`--pm-sidebar-bg`, own scroll) · canvas flex (radial backdrop `--pm-bg → --pm-app-bg`, sheet centered at true paper aspect) · tray 252px (own scroll). The sheet's slot geometry comes from the template's mm values — never hand-drawn.

---

## Part 4 — Named components (only building blocks)

| Class | Looks like / behavior | Used for |
|---|---|---|
| `pm-card` | surface, border, radius 10–14, shadow-card | Boxed content |
| `pm-btn` | gradient accent, on-accent (navy), radius 9, label type; hover: lift + shadow-accent | Primary actions |
| `pm-btn-ghost` | surface + border, radius 9; hover: border darkens | Secondary |
| `pm-btn-sm` | transparent + border, radius 8, label type | In-card small actions |
| `pm-chip` | pill, surface + border, text-secondary; `.on` = accent-soft/accent-text/accent border | Filters |
| `pm-tag` / `pm-tag-sys` / `pm-tag-alb` / `pm-tag-add` | pill 4×11: accent-soft / alt / surface+border / dashed | Tag, system, album, add chips |
| `pm-tile` | aspect 1, radius 9, hover-lift; favorite glyph badge top-right; **selected = 2px accent inset ring + navy scrim 12%** | Photo thumbnails |
| `pm-tile-skeleton` | skeleton bg + shimmer | Loading |
| `pm-nav-item` | row pill radius 9; **active = accent gradient + on-accent + shadow-accent** | Sidebar |
| `pm-eyebrow` | micro type, muted | Section labels |
| `pm-panel` | bg, border, radius 16, shadow-window, padding 24 | Dialogs/menus |
| `pm-status-card` | small card + 8px dot (ok/accent) | Sync, Saved |
| `pm-banner` | pinned card: icon + text + track/accent progress | Jobs |
| `pm-action-pill` | floating pill bar: surface, border, radius 999, shadow-card; segments hover `--pm-track`; favorite segment = favorite-soft/favorite | Lightbox actions |
| `pm-bulk-bar` | replaces the chip row in selection mode: "*n* selected" + Tag · Favorite · Add to album · spacer · Clear (✕) | Multi-select (§5.9) |
| `pm-sheet` | `--pm-paper`, true paper aspect, radius 4, shadow-paper, padding/gaps from template mm | Print canvas |
| `pm-slot` | filled: image + on-hover glass action bar (Adjust·Swap·Replace·Remove) + optional DPI chip bottom-left; empty: 1.5px dashed, centered ＋ "Add photo", hover → accent tint | Canvas slots |
| `pm-rail-page` | 54px mini paper thumb + micro page number; active = 2px accent border | Page rail; `pm-rail-add` = dashed ＋ |
| `pm-tray-tile` | aspect 1, radius 7, hover scale 1.05; **badge**: 16px accent pill top-right, ✓ or count | Tray photos |
| `pm-mini-page` | 74px paper thumb rendering a layout's fills/empties | Print-album cards, layout picker |
| `pm-warn-row` | card row: accent-soft icon square + title/sub + `pm-jump` pill | Pre-flight |

Not in this table → stop and ask; never improvise.

---

## Part 5 — Behavior rules

1–8 unchanged from v1 (optimistic writes via `services`; jobs → `pm-banner`, never blocking; skeletons not spinners; designed empty states; `ui.notify` outcomes + confirm only for irreversible deletes with blast-radius copy; hover on everything clickable; errors are sentences; both themes always correct — free when only tokens are used).

9. **Selection mode & bulk tagging (US-5.1).** Entered by Cmd/Ctrl-click on a tile or a "Select" ghost button in the grid header; every subsequent click toggles; Shift-click extends a range. On first selection the `pm-bulk-bar` replaces the filter chip row: **"*n* selected · Tag · Favorite · Add to album · ✕ Clear"**. *Tag* opens the tag editor in bulk mode (partial tags shown as dashed alt chips with "*name (k/n)*"; Apply is one all-or-nothing transaction, A-6.4). *Favorite* and *Add to album* apply to the whole selection. Esc or ✕ exits; selection survives scrolling but not filter changes.
10. **Paper is honest.** The print canvas renders on `--pm-paper` in both themes, fit-with-border letterboxes are paper-colored, and slot geometry always derives from template millimeters.

---

## Part 6 — Hard rules (wrong → right)

| # | NEVER | INSTEAD |
|---|---|---|
| 1 | Literal colors in page code | `var(--pm-*)` or a `pm-` class only |
| 2 | Stock Quasar look (raised buttons, ALL-CAPS, Material blue) | theme defaults; never pass `color=`, never remove `no-caps` |
| 3 | CSS outside `@layer`, inline `<style>` in pages | all CSS in `theme.py` via `ui.add_css('@layer components {…}')` |
| 4 | New visual patterns inline | Part 4 table or ask |
| 5 | Loading any font or CDN asset | Verdana system stack; icons = NiceGUI's bundled Material set |
| 6 | `font-weight` other than 400/700 | remap: 500→400, 600/800→700 |
| 7 | Fixed column counts for content grids | `repeat(auto-fill, minmax(Npx,1fr))` |
| 8 | Multiple scroll containers per region | one per pane (editor: rail, canvas page, tray each own one) |
| 9 | Type outside §2.2 sizes | the eight named sizes only |
| 10 | Red/green/blue semantics | sage = ok, cream = caution, gold = favorite, apricot = action |
| 11 | Blocking the UI on scan/sync/render | job + `pm-banner` |
| 12 | `ui/` importing `data`/`indexing`/`ai` | `services` only (AD-1; import-linter enforces) |

---

## Part 7 — Workflow contract & self-check

Order per screen: read this doc + `theme.py` → skeleton from Part 3 → components from Part 4 → behavior from Part 5 → self-check. Per-element `.classes()/.style()` may contain only layout utilities and `var(--pm-*)`.

**Self-check (all must pass):**
- [ ] Zero literal colors in page code (grep the diff for `#`, `rgb`, `oklch`)
- [ ] Zero `color=`/elevation props on Quasar elements; zero webfont/CDN references
- [ ] Weights ∈ {400, 700}; sizes ∈ {10.5, 11.5, 12, 13, 15, 17.5, 22}
- [ ] One scroll container per pane; sane at 900px window width
- [ ] Dark mode toggled and correct; print canvas still paper-colored
- [ ] Empty state present; hover everywhere clickable; long work non-blocking
- [ ] Selection mode reachable and bulk bar functional on any grid screen
- [ ] `ui/` imports only `services` (+ `domain`)

**Companion context for Claude Code:** NiceGUI's `llms.md` (API syntax) + this doc (look & behavior) + doc 14 v2 (per-screen specs), all referenced from `CLAUDE.md`.
