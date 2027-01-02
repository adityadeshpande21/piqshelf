"""How PiqShelf looks. Colours, type and shapes are in web/app.css; this installs them and
offers the few kinds of button there are."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

from nicegui import ui
from nicegui.events import ClickEventArguments

from photomanager.ui import media

ClickHandler = Callable[[ClickEventArguments], Any] | Callable[[], Any] | None

_WEB = Path(__file__).parent / "web"
_KINDS = "pm-btn pm-btn-ghost pm-btn-sm pm-icon-btn pm-chip pm-link"


def apply() -> None:
    """Call once, as the first thing on a page."""
    fonts = (_WEB / "fonts" / "mukta.css").read_text().replace("FONTS", media.FONTS)
    ui.add_css(fonts + (_WEB / "app.css").read_text(), shared=True)
    ui.colors(primary="#25667F")
    ui.button.default_props("unelevated no-caps").default_classes("pm-btn")
    _drop_quasar_color(ui.button)
    _drop_quasar_color(ui.chip)
    ui.input.default_props("outlined dense")
    ui.select.default_props("outlined dense options-dense")


def _drop_quasar_color(kind: Any) -> None:
    """NiceGUI gives every button and chip Quasar's `color=primary`, whose !important background
    beats the quiet styles. Without it each one looks the way its class says."""
    if getattr(kind, "_pm_plain", False):
        return
    original = kind.__init__

    def plain_init(self: Any, *args: Any, **kwargs: Any) -> None:
        kwargs.setdefault("color", None)
        original(self, *args, **kwargs)

    kind.__init__ = plain_init
    kind._pm_plain = True


def _button(kind: str, text: str, icon: str | None, on_click: ClickHandler) -> ui.button:
    return ui.button(text, icon=icon, on_click=on_click).classes(remove=_KINDS, add=kind)


def ghost_button(text: str = "", *, icon: str | None = None, on_click: ClickHandler = None) -> ui.button:
    """Anything that isn't the main action of its page or dialog."""
    return _button("pm-btn-ghost", text, icon, on_click)


def small_button(text: str = "", *, icon: str | None = None, on_click: ClickHandler = None) -> ui.button:
    return _button("pm-btn-sm", text, icon, on_click)


def chip_button(text: str = "", *, icon: str | None = None, on_click: ClickHandler = None) -> ui.button:
    return _button("pm-chip", text, icon, on_click)


def link(text: str, on_click: ClickHandler = None) -> ui.button:
    return _button("pm-link", text, None, on_click).props("flat dense")


def icon_button(
    icon: str, *, on_click: ClickHandler = None, tooltip: str | None = None, small: bool = False
) -> ui.button:
    btn = _button("pm-icon-btn", "", icon, on_click).props("flat")
    if small:
        btn.classes("small")
    if tooltip:
        btn.tooltip(tooltip).props(f'aria-label="{tooltip}"')
    return btn


def empty(icon: str, title: str, text: str = "") -> ui.element:
    """A page without content says what to do next. Add a button inside it."""
    box = ui.element("div").classes("pm-empty")
    with box:
        ui.icon(icon)
        ui.label(title).classes("pm-heading")
        if text:
            ui.label(text).classes("pm-body").style("color: var(--pm-text-secondary); max-width: 46ch")
    return box


def photos(n: int) -> str:
    return f"{n:,} photo{'s' if n != 1 else ''}"


def clickable(element: ui.element, on_click: Callable[[], Any], label: str | None = None) -> ui.element:
    """Works with the mouse and the keyboard."""
    element.props('role="button" tabindex="0"')
    if label:
        element.props(f'aria-label="{label.replace(chr(34), "")}"')
    return element.on("click", lambda: on_click()).on("keydown.enter.self", lambda: on_click())
