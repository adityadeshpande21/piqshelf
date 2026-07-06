from __future__ import annotations

from collections.abc import Callable

from nicegui import ui

from photomanager.domain.entities import Photo


class TrayTile:
    """A single photo tile in the print-canvas tray. Distinct from PhotoTile:
    a different visual identity (radius 7, hover-scale) and a "placed" badge
    instead of favorite/selection treatment -- see TrayGrid for why this is a
    standalone component rather than a PhotoTile variant."""

    def __init__(self, photo: Photo, on_click: Callable[[int], None]) -> None:
        self.photo = photo

        self._card = ui.card().tight().classes("pm-tray-tile").on(
            "click", lambda: on_click(photo.id)
        )
        with self._card:
            if photo.thumb_path:
                ui.image(photo.thumb_path).classes("w-full h-full object-cover")
            else:
                ui.skeleton().classes("pm-tile-skeleton w-full h-full")
            self._badge_container = ui.row().classes("gap-0")

    def set_badge(self, count: int) -> None:
        self._badge_container.clear()
        if count <= 0:
            return
        with self._badge_container, ui.element("div").classes("pm-tray-badge"):
            if count == 1:
                ui.icon("check", size="10px")
            else:
                ui.label(str(count)).style("font-size: 10px; font-weight: 700;")
