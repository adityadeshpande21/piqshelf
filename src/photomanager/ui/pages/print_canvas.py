from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from nicegui import ui

from photomanager.domain.entities import PrintPage
from photomanager.search.filters import FilterSet, Page
from photomanager.services import print_service
from photomanager.services.context import AppContext
from photomanager.ui import native_dialogs, theme
from photomanager.ui.components import paper_diagram
from photomanager.ui.components.adjust_overlay import open_adjust_dialog
from photomanager.ui.components.border_settings import open_border_dialog
from photomanager.ui.components.confirm_dialog import open_confirm_dialog
from photomanager.ui.components.layout_picker import open_layout_picker
from photomanager.ui.components.page_rail import PageRail
from photomanager.ui.components.progress_banner import ProgressBanner
from photomanager.ui.components.tray_grid import TrayGrid

_SHEET_WIDTH_PX = 360


@dataclass
class _BorderState:
    width_mm: float
    color: str


def render_print_canvas(
    print_album_id: int, ctx: AppContext, on_back: Callable[[], None]
) -> None:
    print_repo = ctx.print_repo()
    album_repo = ctx.album_repo()
    photo_repo = ctx.read_repo()

    print_album = print_repo.get(print_album_id)
    assert print_album is not None
    paper_w_mm, paper_h_mm = print_service.paper_size_mm(print_album.paper_size)
    pdf_path = ctx.settings.prints_dir / f"{print_album_id}.pdf"

    source_album_id = print_album.source_album_id
    total_photos = album_repo.count_in(source_album_id) if source_album_id is not None else 0
    source_album = album_repo.get(source_album_id) if source_album_id is not None else None
    tray_title = source_album.name if source_album is not None else "Tray"

    pages = print_repo.pages_for(print_album_id)
    initial_page_id: int | None = None
    if print_album.last_viewed_page is not None and any(
        p.id == print_album.last_viewed_page for p in pages
    ):
        initial_page_id = print_album.last_viewed_page
    elif pages:
        initial_page_id = pages[0].id

    state: dict[str, int | None] = {"current_page_id": initial_page_id}
    pending_action: dict[str, int | str | None] = {"mode": None, "slot_index": None}
    border_state = _BorderState(
        width_mm=print_album.border_width_mm, color=print_album.border_color
    )

    # -- handlers (referenced by UI elements built further below) -------------

    def _current_page() -> PrintPage | None:
        page_id = state["current_page_id"]
        return print_repo.get_page(page_id) if page_id is not None else None

    def _select_page(page_id: int) -> None:
        state["current_page_id"] = page_id
        print_repo.set_last_viewed_page(print_album_id, page_id)
        pending_action["mode"] = None
        pending_action["slot_index"] = None
        rail.refresh(page_id)
        _refresh_canvas()

    def _add_page() -> None:
        def _apply(template_id: str) -> None:
            new_page = print_service.add_page(print_album_id, template_id, print_repo)
            _select_page(new_page.id)

        open_layout_picker(print_album.paper_size, None, 0, "add", _apply)

    def _open_change_layout_for(page: PrintPage) -> None:
        filled_count = len(print_repo.placements_for(page.id))

        def _apply(template_id: str) -> None:
            print_service.change_page_layout(page.id, template_id, print_repo)
            rail.refresh(state["current_page_id"])
            if state["current_page_id"] == page.id:
                _refresh_canvas()

        open_layout_picker(print_album.paper_size, page.template_id, filled_count, "change", _apply)

    def _change_layout_for_current() -> None:
        page = _current_page()
        if page is not None:
            _open_change_layout_for(page)

    def _duplicate_page(page_id: int) -> None:
        new_page = print_service.duplicate_page(page_id, print_repo)
        _select_page(new_page.id)

    def _do_delete_page(page_id: int) -> None:
        pages_before = print_repo.pages_for(print_album_id)
        idx = next((i for i, p in enumerate(pages_before) if p.id == page_id), 0)
        print_service.delete_page(page_id, print_repo)
        remaining = print_repo.pages_for(print_album_id)
        new_current = None
        if remaining:
            new_current = remaining[min(idx, len(remaining) - 1)].id
            print_repo.set_last_viewed_page(print_album_id, new_current)
        state["current_page_id"] = new_current
        pending_action["mode"] = None
        pending_action["slot_index"] = None
        rail.refresh(new_current)
        _refresh_canvas()

    def _confirm_delete_page(page: PrintPage) -> None:
        placements = print_repo.placements_for(page.id)
        if not placements:
            _do_delete_page(page.id)
            return
        n = len(placements)
        body = (
            f"This page has {n} photo{'s' if n != 1 else ''}. They'll be removed from the "
            "print album -- your photos and the source album won't be touched."
        )
        open_confirm_dialog(
            "Delete this page?", body, "Delete page", lambda: _do_delete_page(page.id)
        )

    def _move_page(page_id: int, direction: int) -> None:
        print_service.move_page(print_album_id, page_id, direction, print_repo)
        rail.refresh(state["current_page_id"])

    def _reset_pending() -> None:
        pending_action["mode"] = None
        pending_action["slot_index"] = None
        tray_hint.set_text("")
        cancel_btn.set_visibility(False)
        _refresh_canvas()

    def _arm_fill(slot_index: int) -> None:
        pending_action["mode"] = "fill"
        pending_action["slot_index"] = slot_index
        tray_hint.set_text("Tap a photo below to fill the slot.")
        cancel_btn.set_visibility(True)
        _refresh_canvas()

    def _arm_swap(slot_index: int) -> None:
        pending_action["mode"] = "swap_source"
        pending_action["slot_index"] = slot_index
        tray_hint.set_text("Tap another slot to swap -- or this slot again to cancel.")
        cancel_btn.set_visibility(True)
        _refresh_canvas()

    def _open_adjust(placement) -> None:  # type: ignore[no-untyped-def]
        page = _current_page()
        if page is None:
            return
        template = print_service.get_template(page.template_id)
        slot = template.slots[placement.slot_index]
        photo = photo_repo.get(placement.photo_id)
        if photo is None:
            return
        open_adjust_dialog(placement, photo, slot, print_repo, on_done=_refresh_canvas)

    def _do_remove(placement_id: int) -> None:
        print_service.remove(placement_id, print_repo)
        _refresh_canvas()
        _refresh_tray_state()

    def _on_slot_click(slot_index: int, placement) -> None:  # type: ignore[no-untyped-def]
        mode = pending_action["mode"]
        armed_slot = pending_action["slot_index"]
        page = _current_page()
        if page is None:
            return

        if mode == "fill":
            _reset_pending()
            return

        if mode == "swap_source":
            if slot_index == armed_slot:
                _reset_pending()
                return
            assert isinstance(armed_slot, int)
            current_placements = {p.slot_index: p for p in print_repo.placements_for(page.id)}
            armed_placement = current_placements.get(armed_slot)
            if armed_placement is None:
                _reset_pending()
                return
            if placement is None:
                print_service.move(
                    page.id, armed_placement.id, slot_index, armed_placement.photo_id, print_repo
                )
            else:
                print_service.swap(armed_placement, placement, print_repo)
            _reset_pending()

    def _on_tray_click(photo_id: int) -> None:
        if pending_action["mode"] != "fill":
            return
        page = _current_page()
        if page is None:
            return
        slot_index = pending_action["slot_index"]
        assert isinstance(slot_index, int)
        print_service.place(page.id, slot_index, photo_id, print_repo)
        _reset_pending()
        _refresh_tray_state()

    def _refresh_tray_state() -> None:
        if tray is not None:
            tray.refresh_badges(print_repo.placement_counts_for_album(print_album_id))
        if source_album_id is not None:
            placed = len(print_repo.placement_counts_for_album(print_album_id))
            tray_meta_label.set_text(
                f"{total_photos} photo{'s' if total_photos != 1 else ''} · {placed} placed"
            )

    def _refresh_canvas() -> None:
        canvas_container.clear()
        page = _current_page()
        change_layout_btn.set_visibility(page is not None)

        if page is None:
            with canvas_container, ui.column().classes("items-center py-16 gap-3"):
                ui.icon("local_printshop", size="xl").style("color: var(--pm-text-muted)")
                ui.label("No pages yet").classes("pm-body")
                ui.label("Use the + tile in the rail to add one.").classes("pm-caption")
            return

        template = print_service.get_template(page.template_id)
        placements = {p.slot_index: p for p in print_repo.placements_for(page.id)}
        mode = pending_action["mode"]
        armed_slot = pending_action["slot_index"]

        sheet_height_px = _SHEET_WIDTH_PX * paper_h_mm / paper_w_mm
        sheet_bg = border_state.color if border_state.width_mm > 0 else "var(--pm-paper)"
        with canvas_container:
            with ui.element("div").style(
                f"position: relative; width: {_SHEET_WIDTH_PX}px; height: {sheet_height_px}px; "
                f"background: {sheet_bg}; border-radius: 4px; box-shadow: var(--shadow-lift);"
            ):
                for slot_index, slot in enumerate(template.slots):
                    pos_style = paper_diagram.slot_style(
                        slot, paper_w_mm, paper_h_mm, border_state.width_mm
                    )
                    placement = placements.get(slot_index)
                    is_armed = mode == "swap_source" and slot_index == armed_slot
                    classes = "pm-slot armed" if is_armed else "pm-slot"

                    if mode is None and placement is not None:
                        with ui.element("div").classes(classes).style(pos_style):
                            photo = photo_repo.get(placement.photo_id)
                            if photo is not None and photo.thumb_path:
                                ui.image(photo.thumb_path).classes("w-full h-full object-cover")
                            with ui.element("div").classes("pm-slot-actions"):
                                theme.icon_button(
                                    "crop", tooltip="Adjust",
                                    on_click=lambda _, pl=placement: _open_adjust(pl),
                                ).props("size=xs")
                                theme.icon_button(
                                    "swap_horiz", tooltip="Swap",
                                    on_click=lambda _, si=slot_index: _arm_swap(si),
                                ).props("size=xs")
                                theme.icon_button(
                                    "find_replace", tooltip="Replace",
                                    on_click=lambda _, si=slot_index: _arm_fill(si),
                                ).props("size=xs")
                                theme.icon_button(
                                    "close", tooltip="Remove",
                                    on_click=lambda _, pl=placement: _do_remove(pl.id),
                                ).props("size=xs")
                    elif mode is None and placement is None:
                        with ui.element("div").classes(classes + " pm-slot-empty").style(
                            pos_style
                        ).on("click", lambda _, si=slot_index: _arm_fill(si)):
                            ui.icon("add").style("color: var(--pm-text-muted)")
                    else:
                        slot_classes = classes if placement is not None else classes + " pm-slot-empty"
                        with ui.element("div").classes(slot_classes).style(pos_style).on(
                            "click", lambda _, si=slot_index, pl=placement: _on_slot_click(si, pl)
                        ):
                            if placement is not None:
                                photo = photo_repo.get(placement.photo_id)
                                if photo is not None and photo.thumb_path:
                                    ui.image(photo.thumb_path).classes(
                                        "w-full h-full object-cover"
                                    )
                            else:
                                ui.icon("add").style("color: var(--pm-text-muted)")

            page_count = len(print_repo.pages_for(print_album_id))
            ui.label(f"Page {page.position + 1} of {page_count} · {template.label}").classes(
                "pm-caption"
            )

    def _do_render() -> None:
        result = print_service.render(
            print_album_id, print_repo, photo_repo, ctx.settings, ctx.runner
        )
        if result == print_service.RenderStartResult.ALREADY_RUNNING:
            ui.notify("Another job is already running -- try again shortly.")
            return
        if result == print_service.RenderStartResult.PHOTOS_AWAY:
            ui.notify("Connect the drive with these photos first. Prints are made from the originals.")
            return
        ui.notify("Rendering…")

    def _refresh_save_visibility() -> None:
        save_btn.set_visibility(pdf_path.exists())

    async def _do_save() -> None:
        dest = await native_dialogs.pick_save_path(f"{print_album.name}.pdf")
        if dest is not None:
            if print_service.save_pdf(print_album_id, dest, ctx.settings):
                ui.notify(f"Saved to {dest}")
            else:
                ui.notify("Nothing rendered yet -- hit Print / Export first.")

    def _do_delete_album() -> None:
        print_service.delete_print_album(print_album_id, print_repo, ctx.settings)
        on_back()

    def _on_border_done(width_mm: float, color: str) -> None:
        border_state.width_mm = width_mm
        border_state.color = color
        rail.refresh(state["current_page_id"])
        _refresh_canvas()

    def _open_border_settings() -> None:
        open_border_dialog(
            print_album_id, border_state.width_mm, border_state.color, print_repo, _on_border_done
        )

    def _confirm_delete_album() -> None:
        all_pages = print_repo.pages_for(print_album_id)
        total_placements = sum(len(print_repo.placements_for(p.id)) for p in all_pages)
        body = (
            f"This will remove {len(all_pages)} page{'s' if len(all_pages) != 1 else ''} and "
            f"{total_placements} placement{'s' if total_placements != 1 else ''}. "
            "Your photos and the source album won't be touched."
        )
        open_confirm_dialog("Delete print album?", body, "Delete", _do_delete_album)

    # -- layout -----------------------------------------------------------

    with ui.column().classes("w-full min-h-screen gap-0").style("background: var(--pm-bg)"):
        with ui.row().classes("w-full items-center px-6 py-3 gap-4").style(
            "border-bottom: 1px solid var(--pm-border)"
        ):
            theme.icon_button("arrow_back", on_click=on_back)
            ui.label(print_album.name).classes("pm-title")
            ui.chip(print_album.paper_size).classes("pm-chip")
            ui.space()
            change_layout_btn = theme.ghost_button(
                "Change layout", on_click=_change_layout_for_current
            )
            theme.ghost_button("Border", on_click=_open_border_settings)
            save_btn = theme.ghost_button("Save PDF…", on_click=_do_save)
            save_btn.set_visibility(pdf_path.exists())
            ui.button("Print / Export", icon="picture_as_pdf", on_click=_do_render)
            theme.icon_button(
                "delete_outline", tooltip="Delete print album", on_click=_confirm_delete_album
            )

        ProgressBanner(ctx.runner)

        with ui.row().classes("w-full gap-0").style(
            "flex: 1 1 auto; min-height: 0; height: calc(100vh - 130px);"
        ):
            rail = PageRail(
                print_repo, print_album_id, paper_w_mm, paper_h_mm,
                on_select=_select_page, on_add=_add_page,
                on_change_layout=_open_change_layout_for, on_duplicate=_duplicate_page,
                on_delete=_confirm_delete_page, on_move=_move_page,
            )

            canvas_container = ui.column().classes("flex-1 items-center py-10 gap-2").style(
                "overflow-y: auto; "
                "background: radial-gradient(circle at top, var(--pm-bg), var(--pm-app-bg));"
            )

            with ui.column().classes("gap-0").style(
                "width: 252px; flex-shrink: 0; height: 100%; overflow-y: auto; "
                "border-left: 1px solid var(--pm-border);"
            ):
                with ui.column().classes("px-4 py-3 gap-0"):
                    ui.label(tray_title).classes("pm-body-strong")
                    tray_meta_label = ui.label("").classes("pm-caption")
                with ui.row().classes("px-4 items-center gap-2"):
                    tray_hint = ui.label("").classes("pm-caption flex-1")
                    cancel_btn = theme.ghost_button("Cancel", on_click=_reset_pending)
                    cancel_btn.set_visibility(False)

                if source_album_id is None:
                    ui.label("This print album has no source album.").classes(
                        "px-4 pm-caption"
                    )
                    tray = None
                else:

                    def fetch(filters: FilterSet, fetch_page: Page):  # type: ignore[no-untyped-def]
                        photos = album_repo.photos_in(source_album_id, fetch_page)
                        total = album_repo.count_in(source_album_id)
                        return photos, total

                    tray = TrayGrid(fetch, _on_tray_click)

        ui.timer(2.0, _refresh_save_visibility)

    rail.refresh(state["current_page_id"])
    _refresh_canvas()
    _refresh_tray_state()
