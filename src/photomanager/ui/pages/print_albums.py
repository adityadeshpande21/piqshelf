from __future__ import annotations

from collections.abc import Callable

from nicegui import ui

from photomanager.services import print_service
from photomanager.services.context import AppContext
from photomanager.ui import theme
from photomanager.ui.components import paper_diagram
from photomanager.ui.components.confirm_dialog import open_confirm_dialog

_DEFAULT_PAPER_SIZE = "A4"


def render_print_albums(
    ctx: AppContext, on_back: Callable[[], None], on_open: Callable[[int], None]
) -> None:
    print_repo = ctx.print_repo()
    album_repo = ctx.album_repo()

    with ui.column().classes("w-full min-h-screen gap-0").style("background: var(--pm-bg)"):
        with ui.row().classes("w-full items-center px-6 py-3 gap-4").style(
            "border-bottom: 1px solid var(--pm-border)"
        ):
            theme.icon_button("arrow_back", on_click=on_back)
            ui.label("Print albums").classes("pm-title")
            ui.space()
            ui.button(
                "New print album",
                icon="add",
                on_click=lambda: open_new_print_album_dialog(
                    print_repo, album_repo, None, _refresh, on_open
                ),
            )

        container = ui.column().classes("w-full p-6 gap-3")

        def _refresh() -> None:
            container.clear()
            _render_list(container, print_repo, ctx, on_open, _refresh)

        _refresh()


def _render_list(
    container: ui.column,
    print_repo,
    ctx: AppContext,
    on_open: Callable[[int], None],
    on_refresh: Callable[[], None],
) -> None:
    print_albums = print_repo.list_all()
    with container:
        if not print_albums:
            with ui.column().classes("items-center py-16 gap-4 w-full"):
                ui.icon("local_printshop", size="xl").style("color: var(--pm-text-muted)")
                ui.label("No print albums yet").classes("pm-body")
                ui.label("Start one from any album.").classes("pm-caption")
            return

        with ui.element("div").classes(
            "grid w-full [grid-template-columns:repeat(auto-fill,minmax(190px,1fr))]"
        ).style("gap: 18px"):
            for print_album, page_count in print_albums:
                pa = print_album
                with ui.card().tight().classes("pm-card").style(
                    "border-radius: 14px; position: relative;"
                ):
                    with ui.column().classes("cursor-pointer gap-0").on(
                        "click", lambda _, pa=pa: on_open(pa.id)
                    ):
                        pages = print_repo.pages_for(pa.id)
                        with ui.element("div").classes(
                            "w-full h-32 flex items-center justify-center"
                        ).style("background: var(--pm-track);"):
                            if pages:
                                template = print_service.get_template(pages[0].template_id)
                                paper_w_mm, paper_h_mm = print_service.paper_size_mm(pa.paper_size)
                                paper_diagram.render_diagram(
                                    template, paper_w_mm, paper_h_mm, width_px=74
                                )
                        with ui.card_section():
                            ui.label(pa.name).classes("pm-body-strong")
                            ui.label(
                                f"{pa.paper_size} · {page_count} page{'s' if page_count != 1 else ''}"
                            ).classes("pm-caption")

                    with theme.icon_button("more_vert").props("size=sm").style(
                        "position: absolute; top: 8px; right: 8px;"
                    ), ui.menu():
                        ui.item(
                            "Delete",
                            on_click=lambda _, pa=pa: _confirm_delete(
                                pa, print_repo, ctx, on_refresh
                            ),
                        )


def _confirm_delete(
    print_album, print_repo, ctx: AppContext, on_refresh: Callable[[], None]
) -> None:
    pages = print_repo.pages_for(print_album.id)
    total_placements = sum(len(print_repo.placements_for(p.id)) for p in pages)
    body = (
        f"This will remove {len(pages)} page{'s' if len(pages) != 1 else ''} and "
        f"{total_placements} placement{'s' if total_placements != 1 else ''}. "
        "Your photos and the source album won't be touched."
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
            ui.label("New print album").classes("pm-heading")

            if not album_options:
                ui.label("Create an album first — print albums are seeded from one.").classes(
                    "pm-caption"
                )
                with ui.row().classes("justify-end gap-2 w-full"):
                    theme.ghost_button("Close", on_click=dlg.close)
                return

            album_select = ui.select(
                album_options,
                label="Source album",
                value=preselected_album_id or next(iter(album_options)),
            ).classes("w-full")
            name_input = ui.input(label="Name").classes("w-full")
            paper_select = ui.select(
                print_service.paper_sizes(), label="Paper size", value=_DEFAULT_PAPER_SIZE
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
