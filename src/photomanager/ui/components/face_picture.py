from __future__ import annotations

from pathlib import Path

from nicegui import app, ui

_shown: dict[Path, str] = {}


def face_picture(path: Path | None, size: int, radius: str = "50%") -> ui.element:
    """A face, or a quiet stand-in while its photo can't be opened."""
    style = f"width: {size}px; height: {size}px; border-radius: {radius}"
    if path is None:
        with ui.element("span").classes("pm-face").style(style) as box:
            ui.icon("person", size=f"{size // 2}px")
        return box
    if path not in _shown:
        _shown[path] = app.add_static_file(local_file=path)
    return ui.element("img").classes("pm-face").style(style).props(f'src="{_shown[path]}" alt=""')
