from __future__ import annotations

from collections.abc import Callable

from nicegui import ui

from photomanager.domain.entities import Photo
from photomanager.search.filters import FilterSet, Page
from photomanager.ui.components.tray_tile import TrayTile

_PAGE_SIZE = 60

FetchFn = Callable[[FilterSet, Page], tuple[list[Photo], int]]


class TrayGrid:
    """A simpler, single-tap-only sibling of PhotoGrid for the print canvas's
    photo tray -- no ctrl/shift range-selection machinery (never needed here),
    a distinct tile visual (TrayTile), and a refresh_badges() that updates
    "placed" badges in place without reloading/losing scroll position."""

    def __init__(self, fetch: FetchFn, on_photo_click: Callable[[int], None]) -> None:
        self._fetch = fetch
        self._on_click = on_photo_click
        self._offset = 0
        self._total = 0
        self._loading = False
        self._tiles: dict[int, TrayTile] = {}

        with ui.column().classes("w-full gap-0"):
            self._count_label = ui.label("").classes("pm-caption px-2 py-2")
            self._grid_container = ui.element("div").classes("grid w-full px-2").style(
                "gap: 6px; grid-template-columns: repeat(3, 1fr)"
            )
            self._load_more_btn = (
                ui.button("Load more", on_click=self._load_next_page)
                .classes(remove="pm-btn", add="pm-btn-ghost mx-auto my-4")
                .bind_visibility_from(self, "_has_more")
            )

        self._load_next_page()

    @property
    def _has_more(self) -> bool:
        return self._offset < self._total

    def _load_next_page(self) -> None:
        if self._loading:
            return
        self._loading = True
        page = Page(offset=self._offset, limit=_PAGE_SIZE)
        photos, total = self._fetch(FilterSet(), page)
        self._total = total
        self._count_label.set_text(f"{total} photo{'s' if total != 1 else ''}")

        with self._grid_container:
            for photo in photos:
                self._tiles[photo.id] = TrayTile(photo, self._on_click)

        self._offset += len(photos)
        self._loading = False

    def refresh_badges(self, counts: dict[int, int]) -> None:
        for photo_id, tile in self._tiles.items():
            tile.set_badge(counts.get(photo_id, 0))
