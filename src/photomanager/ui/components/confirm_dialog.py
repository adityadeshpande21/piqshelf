from __future__ import annotations

from collections.abc import Callable

from nicegui import ui

from photomanager.ui import theme


def open_confirm_dialog(
    title: str, body: str, confirm_label: str, on_confirm: Callable[[], None]
) -> None:
    """A destructive-action confirm dialog. Uses the app's normal accent-colored
    primary button (never red) -- the design system relies on confirmation
    copy stating the blast radius, not a warning color, to signal destructive
    intent."""
    with ui.dialog() as dlg:
        dlg.open()
        with ui.column().classes("pm-panel w-96 gap-4"):
            ui.label(title).classes("pm-heading")
            ui.label(body).classes("pm-body")
            with ui.row().classes("justify-end gap-2 w-full"):
                theme.ghost_button("Cancel", on_click=dlg.close)

                def _confirm() -> None:
                    dlg.close()
                    on_confirm()

                ui.button(confirm_label, on_click=_confirm)
