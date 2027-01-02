from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace

from nicegui import ui

from photomanager.domain.enums import EmbedderState
from photomanager.search.filters import FilterSet, Page
from photomanager.services import photos as photo_svc
from photomanager.services import sources as sources_svc
from photomanager.services.context import AppContext
from photomanager.ui import theme
from photomanager.ui.components.photo_grid import PhotoGrid
from photomanager.ui.components.progress_banner import ProgressBanner


def render_grid(ctx: AppContext, on_share: Callable[[list[int]], None] | None = None) -> None:
    repo = ctx.read_repo()
    write_repo = ctx.write_repo()
    tag_repo = ctx.tag_repo(write_repo)
    album_repo = ctx.album_repo(write_repo)

    grid_ref: list[PhotoGrid] = []
    current_filters: list[FilterSet] = [FilterSet()]

    def fetch(filters: FilterSet, page: Page):  # type: ignore[no-untyped-def]
        if filters.semantic_query:
            if ctx.embedder_state != EmbedderState.READY:
                message = (
                    "AI model is still loading — try again shortly"
                    if ctx.embedder_state == EmbedderState.LOADING
                    else "Semantic search isn't available on this machine"
                )
                ui.notify(message, color="warning")
                return photo_svc.search_photos(
                    replace(filters, semantic_query=None), page, repo
                )
            return photo_svc.search_photos(
                filters, page, repo, searcher=ctx.searcher(), embedder=ctx.embedder
            )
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

    def render_filter_panel() -> None:
        toolbar_row.clear()
        with toolbar_row:
            from photomanager.ui.components.filter_panel import FilterPanel
            FilterPanel(repo, tag_repo, on_filter_change, ctx.people_repo(write_repo))

    def render_bulk_bar(selected: set[int]) -> None:
        if not selected:
            render_filter_panel()
            return
        toolbar_row.clear()
        with toolbar_row, ui.row().classes(
            "pm-bulk-bar w-full items-center gap-2 px-3 py-1"
        ):
            ui.label(f"{len(selected)} selected").classes("pm-body-strong")
            if on_share is not None:
                theme.ghost_button("Share", on_click=lambda: on_share(list(selected)))
            theme.ghost_button("Tag", on_click=lambda: _open_bulk_tag(selected))
            theme.ghost_button("Favorite", on_click=lambda: _bulk_favorite(selected))
            theme.ghost_button(
                "Add to album", on_click=lambda: _open_add_to_album(selected)
            )
            ui.space()
            theme.ghost_button(
                "Clear", icon="close", on_click=lambda: grid_ref[0].clear_selection()
            )

    def _bulk_favorite(selected: set[int]) -> None:
        photo_svc.set_favorite_many(list(selected), True, write_repo)
        ui.notify(f"Favorited {len(selected)} photo{'s' if len(selected) != 1 else ''}")
        grid_ref[0].refresh(current_filters[0])

    def _open_bulk_tag(selected: set[int]) -> None:
        from photomanager.ui.components.tag_editor import BulkTagEditor

        with ui.dialog() as dlg:
            dlg.open()
            with ui.column().classes("pm-panel w-96 gap-4"):
                ui.label("Tag photos").classes("pm-heading")
                editor = BulkTagEditor(list(selected), tag_repo, write_repo)

                def _apply() -> None:
                    editor.apply()
                    dlg.close()
                    grid_ref[0].refresh(current_filters[0])

                with ui.row().classes("justify-end gap-2 w-full"):
                    theme.ghost_button("Cancel", on_click=dlg.close)
                    ui.button("Apply", on_click=_apply)

    def _open_add_to_album(selected: set[int]) -> None:
        albums = album_repo.list_all()

        with ui.dialog() as dlg:
            dlg.open()
            with ui.column().classes("pm-panel w-80 gap-4"):
                ui.label("Add to album").classes("pm-heading")
                if not albums:
                    ui.label("No albums yet.").classes("pm-body")
                else:
                    def _add(album_id: int) -> None:
                        photo_svc.add_to_album(album_id, list(selected), album_repo)
                        ui.notify(
                            f"Added {len(selected)} photo{'s' if len(selected) != 1 else ''}"
                        )
                        dlg.close()
                        grid_ref[0].refresh(current_filters[0])

                    ui.select(
                        {a.id: a.name for a, _ in albums},
                        label="Album",
                        on_change=lambda e: _add(e.value),
                    ).classes("w-full")
                with ui.row().classes("justify-end w-full"):
                    theme.ghost_button("Cancel", on_click=dlg.close)

    def _on_key(e) -> None:  # type: ignore[no-untyped-def]
        if e.key.escape and e.action.keydown and grid_ref:
            grid_ref[0].clear_selection()

    with ui.column().classes("w-full min-h-screen gap-0").style(
        "background: var(--pm-bg)"
    ):
        with ui.row().classes("w-full items-center px-6 py-3 gap-4").style(
            "border-bottom: 1px solid var(--pm-border)"
        ):
            ui.label("Library").classes("pm-title")
            ui.space()
            theme.ghost_button(
                "Select",
                on_click=lambda: grid_ref[0].enter_select_mode() if grid_ref else None,
            )

        ProgressBanner(ctx.runner)
        folders = sources_svc.list_folders(ctx.settings)
        away = [(s, n) for s, n in folders if not s.connected]
        if away:
            with ui.row().classes("pm-warn-row mx-6 mt-3"):
                ui.icon("link_off", size="xs")
                names = ", ".join(s.label for s, _ in away)
                count = sum(n for _, n in away)
                ui.label(
                    f"{names} isn't connected. Plug in the drive to see its {count:,} photos."
                    if len(away) == 1
                    else f"{names} aren't connected. Plug in the drives to see their {count:,} photos."
                )

        toolbar_row = ui.row().classes("w-full px-6 py-2 items-center").style(
            "border-bottom: 1px solid var(--pm-border)"
        )
        render_filter_panel()

        grid = PhotoGrid(fetch, on_photo_click, on_selection_change=render_bulk_bar)
        grid_ref.append(grid)

    was_busy, last_count = [ctx.runner.is_running()], [repo.count(current_filters[0])]

    def watch() -> None:
        """Photos show up while the first scan runs, and everything new once a scan is done."""
        busy = ctx.runner.is_running()
        finished, was_busy[0] = was_busy[0] and not busy, busy
        if grid.has_selection or not (finished or (busy and last_count[0] < 60)):
            return
        count = repo.count(current_filters[0])
        if count != last_count[0]:
            last_count[0] = count
            grid.refresh(current_filters[0])

    ui.timer(3.0, watch)

    ui.keyboard(on_key=_on_key)
