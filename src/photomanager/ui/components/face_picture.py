from __future__ import annotations

from pathlib import Path

from nicegui import ui


def face_picture(path: Path | None, size: int = 64, radius: str = "999px") -> ui.element:
    """A face, or a quiet placeholder if the photo can't be read right now."""
    style = f"width: {size}px; height: {size}px; border-radius: {radius}; flex: none"
    if path is None:
        holder = ui.element("div").classes("flex items-center justify-center").style(
            f"{style}; background: var(--pm-track)"
        )
        with holder:
            ui.icon("person", size="sm").style("color: var(--pm-text-muted)")
        return holder
    return ui.image(path).props("no-spinner no-transition").style(style)
