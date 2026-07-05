from __future__ import annotations

from nicegui import ui

from photomanager.search.filters import FilterSet, Page
from photomanager.services.context import AppContext


def render_albums(ctx: AppContext, on_back: object) -> None:
    repo = ctx.read_repo()
    album_repo = ctx.album_repo()

    with ui.column().classes("w-full min-h-screen bg-white"):
        with ui.row().classes("w-full items-center px-6 py-3 border-b gap-4"):
            ui.button(icon="arrow_back", on_click=on_back).props("flat round")
            ui.label("Albums").classes("text-xl font-bold text-indigo-600")
            ui.space()
            ui.button(icon="add", on_click=lambda: _create_album_dialog(album_repo, _refresh)).props("flat round")

        albums_container = ui.column().classes("w-full p-4 gap-3")

        def _refresh() -> None:
            albums_container.clear()
            _render_album_list(albums_container, album_repo, repo, ctx, on_back)

        _refresh()


def _render_album_list(container: ui.column, album_repo, repo, ctx: AppContext, on_back) -> None:
    albums = album_repo.list_all()
    with container:
        if not albums:
            with ui.column().classes("items-center py-16 gap-4 w-full"):
                ui.icon("photo_album", size="xl").classes("text-gray-300")
                ui.label("No albums yet").classes("text-gray-400")
                return

        with ui.grid(columns=3).classes("w-full gap-4"):
            for album, count in albums:
                a = album
                with ui.card().tight().classes("cursor-pointer hover:shadow-lg").on(
                    "click", lambda _, a=a: _open_album(a.id, a.name, album_repo, repo, ctx, on_back)
                ):
                    # Cover thumbnail from first photo
                    photos = album_repo.photos_in(a.id, Page(limit=1))
                    if photos and photos[0].thumb_path:
                        ui.image(photos[0].thumb_path).classes("w-full h-32 object-cover")
                    else:
                        ui.element("div").classes("w-full h-32 bg-gray-100 flex items-center justify-center")
                    with ui.card_section():
                        ui.label(a.name).classes("font-semibold")
                        ui.label(f"{count} photo{'s' if count != 1 else ''}").classes("text-xs text-gray-500")


def _open_album(album_id: int, album_name: str, album_repo, repo, ctx: AppContext, on_back) -> None:
    from photomanager.ui.components.photo_grid import PhotoGrid

    with ui.dialog().props("maximized") as dlg:
        dlg.open()
        with ui.column().classes("w-full min-h-screen bg-white"):
            with ui.row().classes("w-full items-center px-6 py-3 border-b gap-4"):
                ui.button(icon="arrow_back", on_click=dlg.close).props("flat round")
                ui.label(album_name).classes("text-xl font-bold text-indigo-600")

            def fetch(filters: FilterSet, page: Page):  # type: ignore[no-untyped-def]
                photos = album_repo.photos_in(album_id, page)
                total = album_repo.count_in(album_id)
                return photos, total

            def on_photo_click(photo_id: int) -> None:
                from photomanager.ui.pages.detail import render_detail
                photo_ids = [p.id for p in album_repo.photos_in(album_id, Page(limit=1000))]
                render_detail(photo_id, ctx, photo_ids, on_close=None)

            PhotoGrid(fetch, on_photo_click)


def _create_album_dialog(album_repo, on_done) -> None:
    with ui.dialog() as dlg:
        dlg.open()
        with ui.card().classes("w-80 p-4 gap-4"):
            ui.label("New Album").classes("text-lg font-semibold")
            name_input = ui.input(label="Album name").classes("w-full")
            with ui.row().classes("justify-end gap-2"):
                ui.button("Cancel", on_click=dlg.close).props("flat")
                def _save() -> None:
                    name = name_input.value.strip()
                    if name:
                        album_repo.create(name)
                        dlg.close()
                        on_done()
                ui.button("Create", on_click=_save)
