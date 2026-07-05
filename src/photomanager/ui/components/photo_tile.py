from __future__ import annotations

from collections.abc import Callable

from nicegui import ui

from photomanager.domain.entities import Photo


class PhotoTile:
    def __init__(self, photo: Photo, on_click: Callable[[int], None]) -> None:
        with ui.card().tight().classes(
            "cursor-pointer hover:shadow-lg transition-shadow relative w-full aspect-square overflow-hidden"
        ).on("click", lambda: on_click(photo.id)):
            if photo.thumb_path:
                ui.image(photo.thumb_path).classes("w-full h-full object-cover")
            else:
                ui.skeleton().classes("w-full h-full")

            if photo.favorite:
                ui.icon("favorite", size="xs").classes(
                    "absolute top-1 right-1 text-red-500 drop-shadow"
                )
