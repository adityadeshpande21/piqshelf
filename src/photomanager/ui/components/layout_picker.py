from __future__ import annotations

from collections.abc import Callable
from typing import Literal

from nicegui import ui

from photomanager.services import print_service
from photomanager.ui import theme
from photomanager.ui.components import paper_diagram

_DIAGRAM_WIDTH_PX = 140


def open_layout_picker(
    paper_size: str,
    current_template_id: str | None,
    current_filled_count: int,
    mode: Literal["add", "change"],
    on_apply: Callable[[str], None],
) -> None:
    """Grid of layout diagrams for this paper size. In "add" mode, a single
    click applies immediately. In "change" mode, picking a smaller template
    shows an inline overflow warning (US-8.8) before the user confirms via
    "Apply layout"."""
    templates_ = print_service.templates_for(paper_size)
    paper_w_mm, paper_h_mm = print_service.paper_size_mm(paper_size)
    selected: dict[str, str | None] = {"id": current_template_id}

    with ui.dialog() as dlg:
        dlg.open()
        with ui.column().classes("pm-panel gap-4"):
            ui.label("Page layout").classes("pm-heading")
            warn_label = ui.label("").classes("pm-warn-row")
            warn_label.set_visibility(False)

            grid = ui.element("div").classes(
                "grid gap-3 [grid-template-columns:repeat(3,1fr)]"
            )

            def _render_grid() -> None:
                grid.clear()
                with grid:
                    for t in templates_:
                        with ui.column().classes("items-center cursor-pointer gap-1").on(
                            "click", lambda _, t=t: _pick(t)
                        ):
                            paper_diagram.render_diagram(
                                t, paper_w_mm, paper_h_mm,
                                width_px=_DIAGRAM_WIDTH_PX, css_class="pm-layout-diagram",
                                selected=(t.id == selected["id"]),
                            )
                            ui.label(t.label).classes("pm-caption")

            def _pick(t) -> None:  # type: ignore[no-untyped-def]
                selected["id"] = t.id
                dropped = max(current_filled_count - len(t.slots), 0)
                if mode == "change" and dropped > 0:
                    noun = "photo" if dropped == 1 else "photos"
                    warn_label.set_text(f"This will remove {dropped} {noun} that don't fit.")
                    warn_label.set_visibility(True)
                else:
                    warn_label.set_visibility(False)

                if mode == "add":
                    dlg.close()
                    on_apply(t.id)
                else:
                    _render_grid()

            _render_grid()

            with ui.row().classes("justify-end gap-2 w-full"):
                theme.ghost_button("Cancel", on_click=dlg.close)
                if mode == "change":
                    def _apply() -> None:
                        assert selected["id"] is not None
                        dlg.close()
                        on_apply(selected["id"])

                    ui.button("Apply layout", on_click=_apply)
