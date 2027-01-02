from __future__ import annotations

from collections.abc import Callable

from nicegui import ui

from photomanager.services import print_service
from photomanager.services.context import AppContext
from photomanager.ui import theme
from photomanager.ui.components import paper_diagram
from photomanager.ui.components.confirm_dialog import open_confirm_dialog
from photomanager.ui.shell import Place, Shell

_DEFAULT_PAPER_SIZE = "A4"


def prints(shell: Shell, place: Place) -> None:
    ctx = shell.ctx
    print_repo, album_repo = ctx.print_repo(), ctx.album_repo()

    def open_one(print_album_id: int) -> None:
        shell.go(Place("print", print_album_id))

    with ui.element("div").classes("pm-top"), ui.element("div").classes("pm-bar"):
        ui.label("Print").classes("pm-title")
        ui.space()
        ui.button(
            "New print", icon="add",
            on_click=lambda: open_new_print_album_dialog(print_repo, album_repo, None, lambda: None, open_one),
        )
    with ui.element("div").classes("pm-body-area"):
        found = print_repo.list_all()
        if not found:
            theme.empty("print", "No prints yet", "Put photos in an album, then lay them out on pages to print.")
            return
        with ui.element("div").classes("pm-cards"):
            for print_album, page_count in found:
                with theme.clickable(
                    ui.element("div"), lambda p=print_album: open_one(p.id), print_album.name
                ).classes("pm-card"):
                    pages = print_repo.pages_for(print_album.id)
                    with ui.element("div").classes("cover flex items-center justify-center"):
                        if pages:
                            width, height = print_service.paper_size_mm(print_album.paper_size)
                            paper_diagram.render_diagram(
                                print_service.get_template(pages[0].template_id), width, height, width_px=74
                            )
                    with ui.row().classes("w-full items-start no-wrap"):
                        with ui.column().classes("gap-0 flex-1").style("min-width: 0"):
                            ui.label(print_album.name).classes("name")
                            ui.label(
                                f"{print_album.paper_size}, {page_count} page{'s' if page_count != 1 else ''}"
                            ).classes("pm-caption")
                        with theme.icon_button("more_horiz", small=True, tooltip="More").on(
                            "click.stop", lambda: None
                        ), ui.menu():
                            ui.menu_item(
                                "Delete this print",
                                lambda p=print_album: _confirm_delete(p, print_repo, ctx, shell.again),
                            )


def print_canvas(shell: Shell, place: Place) -> None:
    from photomanager.ui.pages.print_canvas import render_print_canvas

    if shell.ctx.print_repo().get(place.id) is None:
        shell.go(Place("prints"), remember=False)
        return
    render_print_canvas(place.id, shell.ctx, on_back=lambda: shell.go(Place("prints"), remember=False))


def _confirm_delete(
    print_album, print_repo, ctx: AppContext, on_refresh: Callable[[], None]
) -> None:
    pages = print_repo.pages_for(print_album.id)
    total_placements = sum(len(print_repo.placements_for(p.id)) for p in pages)
    body = (
        f"This will remove {len(pages)} page{'s' if len(pages) != 1 else ''} and "
        f"{total_placements} photo{'s' if total_placements != 1 else ''} on them. "
        "Your photos and the album stay as they are."
    )

    def _do_delete() -> None:
        print_service.delete_print_album(print_album.id, print_repo, ctx.settings)
        on_refresh()

    open_confirm_dialog(f'Delete "{print_album.name}"?', body, "Delete", _do_delete)


def open_new_print_album_dialog(
    print_repo,
    album_repo,
    preselected_album_id: int | None,
    on_done: Callable[[], None],
    on_open: Callable[[int], None],
) -> None:
    albums = album_repo.list_all()
    album_options = {album.id: album.name for album, _ in albums}

    with ui.dialog() as dlg:
        dlg.open()
        with ui.column().classes("pm-panel w-96 gap-4"):
            ui.label("New print").classes("pm-heading")

            if not album_options:
                ui.label("Make an album first. A print is laid out from the photos in one.").classes(
                    "pm-caption"
                )
                with ui.row().classes("justify-end gap-2 w-full"):
                    theme.ghost_button("Close", on_click=dlg.close)
                return

            album_select = ui.select(
                album_options,
                label="Album",
                value=preselected_album_id or next(iter(album_options)),
            ).classes("w-full")
            name_input = ui.input(label="Name").classes("w-full")
            paper_select = ui.select(
                print_service.paper_sizes(), label="Paper", value=_DEFAULT_PAPER_SIZE
            ).classes("w-full")

            def _sync_default_name() -> None:
                if not name_input.value:
                    name_input.value = album_options.get(album_select.value, "")

            album_select.on_value_change(lambda _: _sync_default_name())
            _sync_default_name()

            with ui.row().classes("justify-end gap-2 w-full"):
                theme.ghost_button("Cancel", on_click=dlg.close)

                def _create() -> None:
                    name = name_input.value.strip() or "Untitled"
                    print_album = print_service.create_print_album(
                        name, album_select.value, paper_select.value, print_repo
                    )
                    dlg.close()
                    on_done()
                    on_open(print_album.id)

                ui.button("Create", on_click=_create)
