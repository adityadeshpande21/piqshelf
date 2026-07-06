from __future__ import annotations

from collections.abc import Callable

from nicegui import ui

from photomanager.domain.entities import Photo

TileClickHandler = Callable[[int, bool, bool, bool], None]
"""photo_id, ctrl_held, meta_held, shift_held"""


class PhotoTile:
    def __init__(self, photo: Photo, on_click: TileClickHandler) -> None:
        self.photo = photo

        def _handle_click(e) -> None:  # type: ignore[no-untyped-def]
            mods = e.args or {}
            on_click(
                photo.id,
                bool(mods.get("ctrlKey")),
                bool(mods.get("metaKey")),
                bool(mods.get("shiftKey")),
            )

        self._card = ui.card().tight().classes(
            "pm-tile cursor-pointer relative overflow-hidden"
        ).on("click", _handle_click, args=["ctrlKey", "metaKey", "shiftKey"])

        with self._card:
            if photo.thumb_path:
                ui.image(photo.thumb_path).classes("w-full h-full object-cover")
            else:
                ui.skeleton().classes("pm-tile-skeleton w-full h-full")

            if photo.favorite:
                ui.icon("favorite", size="xs").classes(
                    "absolute top-1 right-1"
                ).style(
                    "color: var(--pm-favorite); "
                    "filter: drop-shadow(0 1px 2px rgba(0,0,0,.35))"
                )

    def set_selected(self, selected: bool) -> None:
        if selected:
            self._card.classes(add="selected")
        else:
            self._card.classes(remove="selected")
