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
    ) -> None:
        self._fetch = fetch
        self._on_click = on_photo_click
        self._filters = filters or FilterSet()
        self._offset = 0
        self._total = 0
        self._loading = False

        with ui.column().classes("w-full gap-0"):
            self._count_label = ui.label("").classes("text-sm text-gray-500 px-4 py-2")
            self._grid_container = ui.element("div").classes(
                "grid gap-1 px-4"
                " [grid-template-columns:repeat(auto-fill,minmax(160px,1fr))]"
            )
            self._load_more_btn = (
                ui.button("Load more", on_click=self._load_next_page)
                .classes("mx-auto my-4")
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
        photos, total = self._fetch(self._filters, page)
        self._total = total
        self._count_label.set_text(f"{total} photo{'s' if total != 1 else ''}")

        with self._grid_container:
            for photo in photos:
                PhotoTile(photo, self._on_click)

        self._offset += len(photos)
        self._loading = False

    def refresh(self, filters: FilterSet | None = None) -> None:
        if filters is not None:
            self._filters = filters
        self._offset = 0
        self._grid_container.clear()
        self._load_next_page()
