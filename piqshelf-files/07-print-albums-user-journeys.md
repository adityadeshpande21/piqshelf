# Photo Manager — Print Albums (Stage 2) — User Journeys

**Doc:** 07 · Stage 2 flow: **Journeys** → Stories → Layouts & Components → Actions → Impact → Structure
**Status:** Reviewed and approved — review decisions folded in below
**Persona:** Same home user on a Mac. Stage 1 is complete: the library is indexed, tagged, favorited, and curated into albums. This stage begins where J5 ends.
**Stage 2 principles (locked during ideation review):**
- The app's hard deliverable is an **exact-physical-size, multi-page PDF**. "Print" is a hand-off of that PDF to the native OS print dialog — printer, driver, tray, copies, and borderless are the OS/printer's job, never the app's.
- Layout is a **template-slot canvas**: pre-defined layouts per paper size, each a set of slot rectangles in real millimeters. No freeform placement, no packing algorithms, no collage engine.
- Fully local and offline. Originals remain strictly read-only. Every print-album operation is consequence-free toward photos, tags, and albums (extends invariant AD-9).

---

## Model (reviewed decisions)

- A **print album** is a new, separate entity: an ordered list of **pages**. Each page = one paper-appropriate **layout template**, filled with **placements** (photo + crop transform: pan, zoom, rotate, fill/fit).
- **Paper size is chosen once per print album** — every page shares it, giving a uniform PDF and one physical print run with no mid-job paper swapping.
- **Templates exist per paper size** and are authored to already respect a typical printer-safe margin.
- A print album is **seeded from one photo album**, which acts as its photo tray/pool. The source album is never modified by anything done in the print album.
- Print albums reference photos by stable id (content hash, AD-3), so arrangements survive folder reorganization, and are stored on the source under `.photoindex/` like everything else (AD-2).
- Deleting a print album deletes pages and placements only — never a photo, tag, favorite, or the source album. Requires explicit confirmation (parallel to A-7.5).

---

## J7. From curated album to a first true-size page

Your "Anniversary 2024" album is ready. You start a print album from it, pick the paper (A4), and land on page 1 with a layout picker: two 4×6, a 4-up grid, one full page, and a few more. You pick one and the empty slots appear on a dimensionally faithful canvas — the page on screen is proportioned exactly like the sheet that will come out of the printer.

**Success:** Within a minute of deciding "I want to print these," you are arranging photos on a real-size page — no export wizard, no DPI questions, nothing technical to configure.

## J8. Composing pages

This is the everyday loop of Stage 2. You fill slots from the album tray, swap two placements, replace one photo with another, delete a placement, and nudge a crop so a face isn't clipped — pan, zoom, rotate, fill-vs-fit, per photo. You add a page, pick a different layout for it, keep going. A page rail shows the whole album; you drag to reorder pages, duplicate a page to reuse its layout, delete one you don't like. The tray marks photos already placed so you can see what's still unused.

**Success:** It feels like arranging a physical scrapbook, not operating software. Every action is reversible, and nothing you do here can ever damage a photo, a tag, or the source album.

## J9. Print day

The album looks right, so you hit Print. The app renders every page at full resolution in the background — same progress banner as indexing, the app stays usable — producing one multi-page PDF at exact physical page dimensions. The PDF opens in the OS print dialog with one reminder: print at 100% / Actual Size, not "fit to page." You print. The 4×6 on paper measures 4×6.

**Success:** What comes out of the printer matches what the canvas promised — true physical size, correct crops, no surprise scaling. Saving the PDF instead of (or as well as) printing is always available.

## J10. Coming back to it

You arrange three pages tonight and close the app. Next weekend you reopen it: the print album is exactly where you left it — every page, placement, and crop intact, no "save" step ever asked for. Because it lives on the source, it travels with the drive like the rest of the library. You add two pages and print the whole thing.

**Success:** Print albums are durable working documents. Hours of arranging compound across sessions and machines instead of evaporating — the same promise J5 makes for tagging.

---

## Out of scope (reviewed decisions)

- **Freeform / collage layout** — no arbitrary placement, rotation jitter, or auto-packing; templates only.
- **Print fulfillment services** — no upload, accounts, payment, or shipping. Nothing leaves the machine.
- **Book-product features** — covers, spines, gutters, binding-aware spreads.
- **Color management beyond sRGB** — no CMYK conversion, ICC soft-proofing, or lab-specific profiles in v1.
- **Driving the printer directly** — no in-app printer list, tray selection, or silent printing; the OS dialog owns all of it.
- **Mixed paper sizes within one print album.**

---

## Review decisions (resolved)

1. **Empty slots at print time — warn, never block.** Pre-flight flags them; the user can print anyway.
2. **Picking a layout presents empty slots — no auto-fill.** Placing photos is always an explicit user act.
3. **Tray = the seeding album only.** To print a photo, add it to the album first; one pool, one mental model.
4. **Template library floor: A4 ships with at least 8 layouts spanning 1–8 photos per page** (at minimum one layout for each photo count, 1 through 8). Other paper sizes follow the same principle, scaled to what fits.

**Carried forward:** cut-guide marks for multi-print layouts (e.g., two 4×6 on A4) — unresolved, revisit at the Layouts step (doc 09).
