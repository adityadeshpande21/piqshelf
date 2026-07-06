from __future__ import annotations

from collections.abc import Callable

from nicegui import ui
from nicegui.events import ValueChangeEventArguments

from photomanager.ui import theme

_MAX_BORDER_MM = 10.0


def open_border_dialog(
    print_album_id: int,
    border_width_mm: float,
    border_color: str,
    print_repo,  # PrintAlbumRepository -- untyped here since ui/ mustn't import data/ directly
    on_done: Callable[[float, str], None],
) -> None:
    """Adjusts the spacing shown around and between every photo on the page,
    and its color -- a per-print-album setting (services.print_service.set_border).
    on_done receives the applied (width_mm, color) so the caller can update
    its own local copy without re-fetching the whole PrintAlbum row."""
    width_mm = border_width_mm
    color = border_color

    with ui.dialog() as dlg:
        dlg.open()
        with ui.column().classes("pm-panel gap-4 w-80"):
            ui.label("Layout border").classes("pm-heading")
            ui.label(
                "Adjust the spacing shown around and between photos, and its color."
            ).classes("pm-caption")

            width_label = ui.label(f"{width_mm:.1f} mm").classes("pm-caption")

            def _on_width(e: ValueChangeEventArguments[float]) -> None:
                nonlocal width_mm
                width_mm = e.value
                width_label.set_text(f"{e.value:.1f} mm")

            ui.slider(
                min=0.0, max=_MAX_BORDER_MM, step=0.5, value=width_mm, on_change=_on_width
            ).classes("w-full")

            def _on_color(e: ValueChangeEventArguments[str]) -> None:
                nonlocal color
                color = e.value

            ui.color_input(
                "Border color", value=color, on_change=_on_color, preview=True
            ).classes("w-full")

            with ui.row().classes("justify-end gap-2 w-full"):
                theme.ghost_button("Cancel", on_click=dlg.close)

                def _apply() -> None:
                    print_repo.set_border(print_album_id, width_mm, color)
                    dlg.close()
                    on_done(width_mm, color)

                ui.button("Apply", on_click=_apply)
