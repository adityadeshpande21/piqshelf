from __future__ import annotations

from nicegui import ui


def slot_style(
    slot,  # type: ignore[no-untyped-def]
    paper_w_mm: float,
    paper_h_mm: float,
    border_width_mm: float = 0.0,
) -> str:
    """CSS percentage-position string for a slot on this paper -- used to
    place an element absolutely inside a same-aspect-ratio container div.
    border_width_mm insets the slot on every side, matching the renderer's
    _inset_slot(): the space this opens up shows the container's own
    background (the border color) both between adjacent slots and at the
    page edge."""
    x = slot.x + border_width_mm
    y = slot.y + border_width_mm
    w = max(slot.w - 2 * border_width_mm, 0.1)
    h = max(slot.h - 2 * border_width_mm, 0.1)
    left = x / paper_w_mm * 100
    top = y / paper_h_mm * 100
    width = w / paper_w_mm * 100
    height = h / paper_h_mm * 100
    return (
        f"position: absolute; left: {left}%; top: {top}%; "
        f"width: {width}%; height: {height}%;"
    )


def render_diagram(
    template,  # type: ignore[no-untyped-def]
    paper_w_mm: float,
    paper_h_mm: float,
    *,
    width_px: int,
    css_class: str = "pm-mini-page",
    selected: bool = False,
    border_width_mm: float = 0.0,
    border_color: str | None = None,
) -> ui.element:
    """Renders a neutral "paper with rectangle slots" diagram at true paper
    aspect ratio -- shared by the print canvas, page rail thumbnails, the
    layout picker, and print-album list cards, so slot geometry is computed
    in exactly one place. border_color overrides the class's default
    (--pm-paper) background when the album has a non-zero border set;
    omitted, the diagram looks exactly as it did before border support."""
    height_px = width_px * paper_h_mm / paper_w_mm
    classes = css_class + (" selected" if selected else "")
    style = f"width: {width_px}px; height: {height_px}px; flex-shrink: 0;"
    if border_color is not None:
        style += f" background: {border_color};"
    with ui.element("div").classes(classes).style(style) as el:
        for slot in template.slots:
            ui.element("div").classes("pm-diagram-slot").style(
                slot_style(slot, paper_w_mm, paper_h_mm, border_width_mm)
            )
    return el
