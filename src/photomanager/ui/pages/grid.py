from __future__ import annotations

from nicegui import ui

from photomanager.search.filters import FilterSet, Page
from photomanager.services import photos as photo_svc
from photomanager.services.context import AppContext
from photomanager.ui.components.photo_grid import PhotoGrid
from photomanager.ui.components.progress_banner import ProgressBanner


def render_grid(ctx: AppContext, on_albums: object, on_settings: object) -> None:
    repo = ctx.read_repo()
    write_repo = ctx.write_repo()
    tag_repo = ctx.tag_repo(write_repo)

    grid_ref: list[PhotoGrid] = []
    current_filters: list[FilterSet] = [FilterSet()]

    def fetch(filters: FilterSet, page: Page):  # type: ignore[no-untyped-def]
        return photo_svc.search_photos(filters, page, repo)

    def on_filter_change(new_filters: FilterSet) -> None:
        current_filters[0] = new_filters
        if grid_ref:
            grid_ref[0].refresh(new_filters)

    def on_photo_click(photo_id: int) -> None:
        from photomanager.ui.pages.detail import render_detail
        page = Page(limit=1000)
        photos, _ = photo_svc.search_photos(current_filters[0], page, repo)
        photo_ids = [p.id for p in photos]
        render_detail(photo_id, ctx, photo_ids, on_close=None)

    with ui.column().classes("w-full min-h-screen bg-white"):
        # Header
        with ui.row().classes("w-full items-center px-6 py-3 border-b gap-4"):
            ui.label("PiqShelf").classes("text-xl font-bold text-indigo-600")
            ui.space()
            ui.button(icon="photo_album", on_click=on_albums).props("flat round").tooltip("Albums")
            ui.button(icon="settings", on_click=on_settings).props("flat round").tooltip("Settings")

        # Progress banner (auto-hides when idle)
        ProgressBanner(ctx.runner)

        # Filter panel
        with ui.row().classes("w-full px-6 py-2 border-b gap-2 items-center"):
            from photomanager.ui.components.filter_panel import FilterPanel
            FilterPanel(repo, tag_repo, on_filter_change)

        # Photo grid
        grid = PhotoGrid(fetch, on_photo_click)
        grid_ref.append(grid)
