from __future__ import annotations

from collections.abc import Callable
from typing import Any

from nicegui import ui
from nicegui.events import ClickEventArguments

ClickHandler = Callable[[ClickEventArguments], Any] | Callable[[], Any] | None

_TOKENS = """
@layer theme {
    :root {
        --pm-app-bg: #EDE5CE;
        --pm-bg: #FAF6EA;
        --pm-sidebar-bg: #F1EAD5;
        --pm-surface: #FFFDF6;
        --pm-border: #DFD6BA;
        --pm-text: #202C39;
        --pm-text-secondary: #44556A;
        --pm-text-muted: #8A93A0;
        --pm-accent: #F29559;
        --pm-accent-hi: #F6A873;
        --pm-accent-soft: #FBE3CF;
        --pm-accent-text: #A85B22;
        --pm-on-accent: #202C39;
        --pm-favorite: #B58A1F;
        --pm-favorite-soft: #F7ECC9;
        --pm-alt-bg: #E8E4CF;
        --pm-alt-text: #6E6845;
        --pm-ok: #8F8A61;
        --pm-track: #EFE8D2;
        --pm-skeleton: #E6DDC2;
        --pm-overlay: rgba(32, 44, 57, .45);
        --pm-paper: #FDFBF4;
        --pm-dpi-warn-bg: #F2D492;
        --pm-dpi-warn-text: #5C4A1C;

        --shadow-card: 0 1px 2px rgba(32, 44, 57, .06), 0 1px 3px rgba(32, 44, 57, .08);
        --shadow-lift: 0 4px 10px rgba(32, 44, 57, .12), 0 2px 4px rgba(32, 44, 57, .08);
        --shadow-window: 0 12px 32px rgba(32, 44, 57, .18), 0 4px 12px rgba(32, 44, 57, .1);
        --shadow-accent: 0 4px 12px rgba(242, 149, 89, .35);
    }

    body.body--dark {
        --pm-app-bg: #18212B;
        --pm-bg: #202C39;
        --pm-sidebar-bg: #1C2632;
        --pm-surface: #283845;
        --pm-border: #3A4E5F;
        --pm-text: #F4EEDD;
        --pm-text-secondary: #CDC9B8;
        --pm-text-muted: #8E99A5;
        --pm-accent-soft: #4E3A28;
        --pm-accent-text: #F8C79E;
        --pm-favorite: #F2D492;
        --pm-favorite-soft: #453D26;
        --pm-alt-bg: #39402F;
        --pm-alt-text: #C6BE97;
        --pm-ok: #B8B08D;
        --pm-track: #243342;
        --pm-skeleton: #2E4050;
        --pm-overlay: rgba(12, 18, 24, .6);
        --pm-paper: #FBF8EE;

        --shadow-card: 0 1px 2px rgba(0, 0, 0, .3), 0 1px 3px rgba(0, 0, 0, .35);
        --shadow-lift: 0 4px 10px rgba(0, 0, 0, .4), 0 2px 4px rgba(0, 0, 0, .3);
        --shadow-window: 0 12px 32px rgba(0, 0, 0, .5), 0 4px 12px rgba(0, 0, 0, .35);
    }
}
"""

_COMPONENTS = """
@layer components {
    body {
        background: var(--pm-app-bg);
        color: var(--pm-text);
        font-family: Verdana, Geneva, Tahoma, sans-serif;
    }

    /* type scale */
    .pm-display { font-size: 22px; font-weight: 700; line-height: 1.2; }
    .pm-title { font-size: 17.5px; font-weight: 700; letter-spacing: -0.01em; line-height: 1.2; }
    .pm-heading { font-size: 15px; font-weight: 700; line-height: 1.2; }
    .pm-body-strong { font-size: 13px; font-weight: 700; line-height: 1.45; }
    .pm-body { font-size: 13px; font-weight: 400; line-height: 1.45; }
    .pm-label { font-size: 12px; font-weight: 700; line-height: 1.2; }
    .pm-caption { font-size: 11.5px; font-weight: 400; line-height: 1.45; color: var(--pm-text-muted); }
    .pm-micro { font-size: 10.5px; font-weight: 700; text-transform: uppercase; letter-spacing: 0.05em; line-height: 1.2; }

    @media (prefers-reduced-motion: no-preference) {
        .pm-card, .pm-tile, .pm-nav-item, .pm-chip, .pm-tag, .pm-btn, .pm-btn-ghost,
        .pm-btn-sm, .pm-tray-tile, .pm-icon-btn {
            transition: transform .14s ease, box-shadow .14s ease, background .12s ease,
                border-color .12s ease, color .12s ease;
        }
        .pm-panel { transition: opacity .18s ease, transform .18s ease; }
        .pm-tile-skeleton { animation: pm-shimmer 1.8s ease-in-out infinite; }
    }

    @keyframes pm-shimmer {
        0%, 100% { opacity: .55; }
        50% { opacity: .85; }
    }

    /* cards */
    .pm-card {
        background: var(--pm-surface);
        border: 1px solid var(--pm-border);
        border-radius: 12px;
        box-shadow: var(--shadow-card);
    }
    .pm-card:hover {
        transform: translateY(-2px);
        box-shadow: var(--shadow-lift);
    }

    /* buttons */
    .pm-btn {
        background: linear-gradient(180deg, var(--pm-accent-hi), var(--pm-accent));
        color: var(--pm-on-accent) !important;
        border-radius: 9px;
        font-size: 13px;
        font-weight: 700;
        border: none;
    }
    .pm-btn:hover {
        transform: translateY(-2px);
        box-shadow: var(--shadow-accent);
    }
    .pm-btn-ghost {
        background: var(--pm-surface);
        color: var(--pm-text) !important;
        border: 1px solid var(--pm-border);
        border-radius: 9px;
        font-size: 13px;
        font-weight: 700;
    }
    .pm-btn-ghost:hover {
        border-color: var(--pm-text-secondary);
    }
    .pm-btn-sm {
        background: transparent;
        color: var(--pm-text-secondary) !important;
        border: 1px solid var(--pm-border);
        border-radius: 8px;
        font-size: 12px;
        font-weight: 700;
    }
    .pm-icon-btn {
        background: transparent;
        color: var(--pm-text-secondary) !important;
        border-radius: 9px;
    }
    .pm-icon-btn:hover {
        background: var(--pm-track);
    }

    /* chips / tags */
    .pm-chip {
        border-radius: 999px;
        background: var(--pm-surface);
        border: 1px solid var(--pm-border);
        color: var(--pm-text-secondary) !important;
        font-size: 12px;
        font-weight: 700;
    }
    .pm-chip.on {
        background: var(--pm-accent-soft);
        color: var(--pm-accent-text) !important;
        border-color: var(--pm-accent);
    }
    .pm-chip.on.favorite {
        background: var(--pm-favorite-soft);
        color: var(--pm-favorite) !important;
        border-color: var(--pm-favorite);
    }

    .pm-tag, .pm-tag-sys, .pm-tag-alb, .pm-tag-add, .pm-tag-partial {
        display: inline-flex;
        align-items: center;
        border-radius: 999px;
        padding: 4px 11px;
        font-size: 12px;
        font-weight: 700;
    }
    .pm-tag { background: var(--pm-accent-soft); color: var(--pm-accent-text); }
    .pm-tag-sys { background: var(--pm-alt-bg); color: var(--pm-alt-text); }
    .pm-tag-alb { background: var(--pm-surface); border: 1px solid var(--pm-border); color: var(--pm-text-secondary); }
    .pm-tag-add { background: transparent; border: 1.5px dashed var(--pm-border); color: var(--pm-text-muted); }
    .pm-tag-partial { background: var(--pm-alt-bg); border: 1.5px dashed var(--pm-alt-text); color: var(--pm-alt-text); }

    /* people */
    .pm-people-grid {
        display: grid;
        width: 100%;
        gap: 18px;
        grid-template-columns: repeat(auto-fill, minmax(150px, 1fr));
    }
    .pm-people-grid.wide { grid-template-columns: repeat(auto-fill, minmax(300px, 1fr)); }

    /* tiles */
    .pm-tile {
        aspect-ratio: 1;
        border-radius: 9px;
        position: relative;
    }
    .pm-tile:hover {
        transform: translateY(-2px);
        box-shadow: var(--shadow-lift);
    }
    .pm-tile.selected::after {
        content: "";
        position: absolute;
        inset: 0;
        box-shadow: inset 0 0 0 3px var(--pm-accent);
        background: rgba(32, 44, 57, .12);
        border-radius: inherit;
        pointer-events: none;
    }
    .pm-tile.selected::before, .pm-tile.pm-choice::before {
        content: "";
        position: absolute;
        z-index: 1;
        top: 7px;
        left: 7px;
        width: 22px;
        height: 22px;
        border-radius: 999px;
        border: 2px solid #fff;
        background: rgba(32, 44, 57, .35);
        pointer-events: none;
    }
    .pm-tile.selected::before {
        content: "✓";
        display: flex;
        align-items: center;
        justify-content: center;
        color: #202C39;
        background: var(--pm-accent);
        font-size: 12px;
        font-weight: 700;
    }
    .pm-tile.pm-choice:not(.selected) img { opacity: .5; }

    /* stays in reach while the photos scroll */
    .pm-sticky {
        position: sticky;
        top: 0;
        z-index: 5;
        background: var(--pm-bg);
        border-bottom: 1px solid var(--pm-border);
    }
    .pm-badge-new {
        background: var(--pm-accent-soft);
        color: var(--pm-accent-text);
        border-radius: 999px;
        padding: 2px 9px;
        font-size: 11.5px;
        font-weight: 700;
    }
    .pm-tile-skeleton {
        background: var(--pm-skeleton);
        border-radius: 9px;
    }

    /* nav */
    .pm-nav-item {
        border-radius: 9px;
        font-size: 13px;
        font-weight: 700;
        color: var(--pm-text-secondary);
    }
    .pm-nav-item.active {
        background: linear-gradient(180deg, var(--pm-accent-hi), var(--pm-accent));
        color: var(--pm-on-accent);
        box-shadow: var(--shadow-accent);
    }
    .pm-eyebrow {
        font-size: 10.5px;
        font-weight: 700;
        text-transform: uppercase;
        letter-spacing: 0.05em;
        color: var(--pm-text-muted);
    }

    /* panels */
    .pm-panel {
        background: var(--pm-surface);
        border: 1px solid var(--pm-border);
        border-radius: 16px;
        box-shadow: var(--shadow-window);
        padding: 24px;
    }

    .pm-status-card {
        background: var(--pm-surface);
        border: 1px solid var(--pm-border);
        border-radius: 10px;
    }
    .pm-status-dot {
        width: 8px;
        height: 8px;
        border-radius: 999px;
        background: var(--pm-ok);
        display: inline-block;
    }
    .pm-status-dot.accent { background: var(--pm-accent); }

    .pm-banner {
        background: var(--pm-surface);
        border: 1px solid var(--pm-border);
        border-radius: 10px;
    }
    .pm-banner .q-linear-progress {
        color: var(--pm-accent);
        background: var(--pm-track) !important;
    }

    .pm-action-pill {
        background: rgba(32, 44, 57, .65);
        backdrop-filter: blur(8px);
        border-radius: 999px;
        box-shadow: var(--shadow-card);
    }
    .pm-action-pill .pm-favorite-on {
        background: var(--pm-favorite-soft);
        color: var(--pm-favorite);
    }

    .pm-bulk-bar {
        border-radius: 999px;
    }

    /* overlays */
    .pm-overlay-scrim {
        background: var(--pm-overlay);
        backdrop-filter: blur(6px);
    }

    /* print albums */
    .pm-tray-tile {
        aspect-ratio: 1;
        border-radius: 7px;
        cursor: pointer;
        position: relative;
        overflow: hidden;
    }
    .pm-tray-tile:hover {
        transform: scale(1.05);
    }
    .pm-tray-badge {
        position: absolute;
        top: 4px;
        right: 4px;
        min-width: 16px;
        height: 16px;
        padding: 0 3px;
        border-radius: 999px;
        background: var(--pm-accent);
        color: var(--pm-on-accent);
        display: flex;
        align-items: center;
        justify-content: center;
        font-size: 10px;
        font-weight: 700;
    }

    .pm-slot {
        position: relative;
        overflow: hidden;
        border-radius: 4px;
    }
    .pm-slot.armed {
        box-shadow: inset 0 0 0 2px var(--pm-accent);
    }
    .pm-slot-empty {
        border: 1.5px dashed var(--pm-border);
        display: flex;
        align-items: center;
        justify-content: center;
        cursor: pointer;
    }
    .pm-slot-empty:hover {
        background: var(--pm-accent-soft);
    }
    .pm-slot-actions {
        position: absolute;
        inset: auto 6px 6px 6px;
        display: flex;
        justify-content: center;
        gap: 4px;
        background: rgba(32, 44, 57, .65);
        backdrop-filter: blur(8px);
        border-radius: 999px;
        padding: 4px 6px;
        opacity: 0;
        pointer-events: none;
    }
    .pm-slot:hover .pm-slot-actions {
        opacity: 1;
        pointer-events: auto;
    }

    .pm-rail-page {
        border: 1px solid var(--pm-border);
        border-radius: 4px;
        cursor: pointer;
        background: var(--pm-paper);
        position: relative;
    }
    .pm-rail-page.active {
        box-shadow: inset 0 0 0 2px var(--pm-accent);
    }
    .pm-rail-add {
        border: 1.5px dashed var(--pm-border);
        border-radius: 4px;
        display: flex;
        align-items: center;
        justify-content: center;
        cursor: pointer;
        color: var(--pm-text-muted);
    }
    .pm-rail-add:hover {
        border-color: var(--pm-accent);
        color: var(--pm-accent-text);
    }

    .pm-mini-page, .pm-layout-diagram {
        background: var(--pm-paper);
        border: 1px solid var(--pm-border);
        border-radius: 4px;
        position: relative;
    }
    .pm-layout-diagram {
        cursor: pointer;
    }
    .pm-layout-diagram.selected {
        box-shadow: inset 0 0 0 2px var(--pm-accent);
    }
    .pm-diagram-slot {
        background: var(--pm-track);
        border-radius: 2px;
        position: absolute;
    }

    .pm-warn-row {
        background: var(--pm-dpi-warn-bg);
        color: var(--pm-dpi-warn-text);
        border-radius: 8px;
        padding: 8px 12px;
        display: flex;
        align-items: center;
        gap: 8px;
        font-size: 12px;
        font-weight: 700;
    }
}
"""

CSS = _TOKENS + _COMPONENTS


def apply() -> None:
    """Install the Autumn Harvest design system: tokens, component classes, and
    Quasar element defaults. Call once, as the first thing rendered on a page."""
    ui.add_css(CSS, shared=True)
    ui.colors(primary="#F29559")

    ui.button.default_props("unelevated no-caps").default_classes("pm-btn")
    # NiceGUI gives every button and chip Quasar's `color=primary`, whose !important background
    # beats the quiet styles (pm-btn-ghost, pm-btn-sm, pm-icon-btn, pm-chip). Without it
    # each one looks the way its class says.
    _drop_quasar_color(ui.button)
    _drop_quasar_color(ui.chip)
    ui.input.default_props("outlined dense")
    ui.select.default_props("outlined dense")
    ui.chip.default_classes("pm-chip")
    ui.menu.default_classes("pm-panel")


def _drop_quasar_color(kind: Any) -> None:
    if getattr(kind, "_pm_plain", False):
        return
    original = kind.__init__

    def plain_init(self: Any, *args: Any, **kwargs: Any) -> None:
        kwargs.setdefault("color", None)
        original(self, *args, **kwargs)

    kind.__init__ = plain_init
    kind._pm_plain = True


def ghost_button(text: str = "", *, icon: str | None = None, on_click: ClickHandler = None) -> ui.button:
    """A secondary action button (pm-btn-ghost) -- use for anything that isn't the
    primary action of its screen/dialog, since ui.button defaults to pm-btn."""
    btn = ui.button(text, icon=icon, on_click=on_click)
    return btn.classes(remove="pm-btn", add="pm-btn-ghost")


def icon_button(icon: str, *, on_click: ClickHandler = None, tooltip: str | None = None) -> ui.button:
    """A round icon-only affordance (header back/settings/albums buttons etc.) --
    the icon-only sibling of pm-btn-sm; Part 4 has no dedicated class for this shape."""
    btn = ui.button(icon=icon, on_click=on_click).props("flat round")
    btn.classes(remove="pm-btn", add="pm-icon-btn")
    if tooltip:
        btn.tooltip(tooltip)
    return btn
