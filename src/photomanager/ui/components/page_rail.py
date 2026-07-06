from __future__ import annotations

from collections.abc import Callable

from nicegui import ui

from photomanager.domain.entities import PrintPage
from photomanager.services import print_service
from photomanager.ui import theme
from photomanager.ui.components import paper_diagram

_THUMB_WIDTH_PX = 54


class PageRail:
    """Vertical page-thumbnail rail on the left of the print canvas. The
    overflow-menu button is a SIBLING of the click-to-select thumbnail div
    (not nested inside it), so the two never fight over the same click --
    this NiceGUI version's Element.on() has no documented stop-propagation
    modifier to rely on instead."""

    def __init__(
        self,
        print_repo,  # PrintAlbumRepository -- untyped here since ui/ mustn't import data/ directly
        print_album_id: int,
        paper_w_mm: float,
        paper_h_mm: float,
        *,
        on_select: Callable[[int], None],
        on_add: Callable[[], None],
        on_change_layout: Callable[[PrintPage], None],
        on_duplicate: Callable[[int], None],
        on_delete: Callable[[PrintPage], None],
        on_move: Callable[[int, int], None],
    ) -> None:
        self._print_repo = print_repo
        self._print_album_id = print_album_id
        self._paper_w_mm = paper_w_mm
        self._paper_h_mm = paper_h_mm
        self._on_select = on_select
        self._on_add = on_add
        self._on_change_layout = on_change_layout
        self._on_duplicate = on_duplicate
        self._on_delete = on_delete
        self._on_move = on_move

        self._container = ui.column().classes("gap-3 p-2 items-center").style(
            "width: 92px; flex-shrink: 0; height: 100%; overflow-y: auto; "
            "background: var(--pm-sidebar-bg);"
        )

    def refresh(self, selected_page_id: int | None) -> None:
        self._container.clear()
        pages = self._print_repo.pages_for(self._print_album_id)
        thumb_height_px = _THUMB_WIDTH_PX * self._paper_h_mm / self._paper_w_mm

        with self._container:
            for page in pages:
                template = print_service.get_template(page.template_id)
                with ui.column().classes("items-center gap-1 relative"):
                    with ui.element("div").on(
                        "click", lambda _, p=page: self._on_select(p.id)
                    ):
                        css_class = "pm-rail-page" + (
                            " active" if page.id == selected_page_id else ""
                        )
                        paper_diagram.render_diagram(
                            template, self._paper_w_mm, self._paper_h_mm,
                            width_px=_THUMB_WIDTH_PX, css_class=css_class,
                        )
                    ui.label(str(page.position + 1)).classes("pm-micro")

                    with theme.icon_button("more_vert").props("size=xs").style(
                        "position: absolute; top: -4px; right: -4px;"
                    ), ui.menu():
                        ui.item(
                            "Change layout",
                            on_click=lambda _, p=page: self._on_change_layout(p),
                        )
                        ui.item(
                            "Duplicate",
                            on_click=lambda _, p=page: self._on_duplicate(p.id),
                        )
                        ui.item("Move up", on_click=lambda _, p=page: self._on_move(p.id, -1))
                        ui.item(
                            "Move down", on_click=lambda _, p=page: self._on_move(p.id, 1)
                        )
                        ui.separator()
                        ui.item("Delete", on_click=lambda _, p=page: self._on_delete(p))

            with ui.element("div").classes("pm-rail-add").style(
                f"width: {_THUMB_WIDTH_PX}px; height: {thumb_height_px}px;"
            ).on("click", lambda: self._on_add()):
                ui.icon("add")
