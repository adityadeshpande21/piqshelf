from __future__ import annotations

from collections.abc import Callable

from nicegui import ui

from photomanager.domain.entities import Photo
from photomanager.search.filters import FilterSet, Page
from photomanager.ui.components.photo_tile import PhotoTile

_PAGE_SIZE = 60

FetchFn = Callable[[FilterSet, Page], tuple[list[Photo], int]]


class PhotoGrid:
    def __init__(
        self,
        fetch: FetchFn,
        on_photo_click: Callable[[int], None],
        filters: FilterSet | None = None,
        on_selection_change: Callable[[set[int]], None] | None = None,
    ) -> None:
        self._fetch = fetch
        self._on_click = on_photo_click
        self._on_selection_change = on_selection_change
        self._filters = filters or FilterSet()
        self._offset = 0
        self._total = 0
        self._loading = False

        self._order: list[int] = []
        self._tiles: dict[int, PhotoTile] = {}
        self._selected: set[int] = set()
        self._select_mode = False
        self._last_clicked_index: int | None = None

        with ui.column().classes("w-full gap-0"):
            self._count_label = ui.label("").classes("pm-caption px-4 py-2")
            # w-full is load-bearing: as a flex item in a NiceGUI column the div
            # otherwise shrinks to content width, and auto-fill over an indefinite
            # width collapses to a single 160px track.
            self._grid_container = ui.element("div").classes("grid w-full px-4").style(
                "gap: 7px; grid-template-columns: repeat(auto-fill, minmax(160px, 1fr))"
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

    @property
    def has_selection(self) -> bool:
        return self._select_mode or bool(self._selected)

    def _load_next_page(self) -> None:
        if self._loading:
            return
        self._loading = True
        page = Page(offset=self._offset, limit=_PAGE_SIZE)
        photos, total = self._fetch(self._filters, page)
        self._total = total
        self._count_label.set_text(f"{total} photo{'s' if total != 1 else ''}")

        with self._grid_container:
            for photo in photos:
                self._order.append(photo.id)
                self._tiles[photo.id] = PhotoTile(photo, self._on_tile_click)

        self._offset += len(photos)
        self._loading = False

    def refresh(self, filters: FilterSet | None = None) -> None:
        if filters is not None:
            self._filters = filters
        self.clear_selection()
        self._offset = 0
        self._order = []
        self._tiles = {}
        self._grid_container.clear()
        self._load_next_page()

    def enter_select_mode(self) -> None:
        self._select_mode = True

    def clear_selection(self) -> None:
        if not self._selected and not self._select_mode:
            return
        for photo_id in self._selected:
            tile = self._tiles.get(photo_id)
            if tile:
                tile.set_selected(False)
        self._selected = set()
        self._select_mode = False
        self._last_clicked_index = None
        if self._on_selection_change:
            self._on_selection_change(self._selected)

    def _on_tile_click(self, photo_id: int, ctrl: bool, meta: bool, shift: bool) -> None:
        if not self._select_mode and not (ctrl or meta):
            self._on_click(photo_id)
            return

        if not self._select_mode:
            self._select_mode = True

        index = self._order.index(photo_id) if photo_id in self._order else None

        if shift and self._last_clicked_index is not None and index is not None:
            lo, hi = sorted((self._last_clicked_index, index))
            for photo_id_in_range in self._order[lo : hi + 1]:
                self._select(photo_id_in_range)
        else:
            self._toggle(photo_id)

        self._last_clicked_index = index

        if self._on_selection_change:
            self._on_selection_change(self._selected)

    def _select(self, photo_id: int) -> None:
        if photo_id not in self._selected:
            self._selected.add(photo_id)
            tile = self._tiles.get(photo_id)
            if tile:
                tile.set_selected(True)

    def _toggle(self, photo_id: int) -> None:
        if photo_id in self._selected:
            self._selected.discard(photo_id)
            tile = self._tiles.get(photo_id)
            if tile:
                tile.set_selected(False)
        else:
            self._select(photo_id)
