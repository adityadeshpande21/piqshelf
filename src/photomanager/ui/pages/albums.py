from __future__ import annotations

from collections.abc import Callable

from nicegui import ui

from photomanager.search.filters import FilterSet, Page
from photomanager.services.context import AppContext
from photomanager.ui import theme


def render_albums(
    ctx: AppContext,
    on_back: Callable[[], None],
    on_open_print_canvas: Callable[[int], None],
) -> None:
    repo = ctx.read_repo()
    album_repo = ctx.album_repo()

    with ui.column().classes("w-full min-h-screen gap-0").style(
        "background: var(--pm-bg)"
    ):
        with ui.row().classes("w-full items-center px-6 py-3 gap-4").style(
            "border-bottom: 1px solid var(--pm-border)"
        ):
            theme.icon_button("arrow_back", on_click=on_back)
            ui.label("Albums").classes("pm-title")
            ui.space()
            ui.button(
                icon="add", on_click=lambda: _create_album_dialog(album_repo, _refresh)
            ).props("round")

        albums_container = ui.column().classes("w-full p-6 gap-3")

        def _refresh() -> None:
            albums_container.clear()
            _render_album_list(
                albums_container, album_repo, repo, ctx, on_back, on_open_print_canvas
            )

        _refresh()


def _render_album_list(
    container: ui.column,
    album_repo,
    repo,
    ctx: AppContext,
    on_back,
    on_open_print_canvas: Callable[[int], None],
) -> None:
    albums = album_repo.list_all()
    with container:
        if not albums:
            with ui.column().classes("items-center py-16 gap-4 w-full"):
                ui.icon("photo_album", size="xl").style("color: var(--pm-text-muted)")
                ui.label("No albums yet").classes("pm-body").style(
                    "color: var(--pm-text-muted)"
                )
                return

        with ui.element("div").classes(
            "grid w-full"
            " [grid-template-columns:repeat(auto-fill,minmax(190px,1fr))]"
        ).style("gap: 18px"):
            for album, count in albums:
                a = album
                with ui.card().tight().classes("pm-card cursor-pointer").style(
                    "border-radius: 14px"
                ).on(
                    "click",
                    lambda _, a=a: _open_album(
                        a.id, a.name, album_repo, repo, ctx, on_back, on_open_print_canvas
                    ),
                ):
                    photos = album_repo.photos_in(a.id, Page(limit=1))
                    if photos and photos[0].thumb_path:
                        ui.image(photos[0].thumb_path).classes("w-full h-32 object-cover")
                    else:
                        ui.element("div").classes("w-full h-32").style(
                            "background: var(--pm-track)"
                        )
                    with ui.card_section():
                        ui.label(a.name).classes("pm-body-strong")
                        ui.label(f"{count} photo{'s' if count != 1 else ''}").classes(
                            "pm-caption"
                        )


def _open_album(
    album_id: int,
    album_name: str,
    album_repo,
    repo,
    ctx: AppContext,
    on_back,
    on_open_print_canvas: Callable[[int], None],
) -> None:
    from photomanager.ui.components.photo_grid import PhotoGrid

    with ui.dialog().props("maximized") as dlg:
        dlg.open()
        with ui.column().classes("w-full min-h-screen gap-0").style(
            "background: var(--pm-bg)"
        ):
            with ui.row().classes("w-full items-center px-6 py-3 gap-4").style(
                "border-bottom: 1px solid var(--pm-border)"
            ):
                theme.icon_button("arrow_back", on_click=dlg.close)
                ui.label(album_name).classes("pm-title")
                ui.space()

                def _create_print_album_from_here() -> None:
                    from photomanager.ui.pages.print_albums import (
                        open_new_print_album_dialog,
                    )

                    def _on_open(print_album_id: int) -> None:
                        dlg.close()
                        on_open_print_canvas(print_album_id)

                    open_new_print_album_dialog(
                        ctx.print_repo(), album_repo, album_id, lambda: None, _on_open
                    )

                theme.ghost_button(
                    "Create print album",
                    icon="local_printshop",
                    on_click=_create_print_album_from_here,
                )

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
        with ui.column().classes("pm-panel w-80 gap-4"):
            ui.label("New Album").classes("pm-heading")
            name_input = ui.input(label="Album name").classes("w-full")
            with ui.row().classes("justify-end gap-2 w-full"):
                theme.ghost_button("Cancel", on_click=dlg.close)

                def _save() -> None:
                    name = name_input.value.strip()
                    if name:
                        album_repo.create(name)
                        dlg.close()
                        on_done()
                ui.button("Create", on_click=_save)
