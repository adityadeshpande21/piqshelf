from __future__ import annotations

from collections.abc import Callable

from nicegui import ui

from photomanager.services.context import AppContext


def render_reconnect(ctx: AppContext, on_change_folder: Callable[[], None]) -> None:
    from photomanager.ui import theme

    with ui.column().classes("w-full h-screen items-center justify-center gap-6").style(
        "background: var(--pm-app-bg)"
    ):
        ui.icon("link_off", size="xl").style("color: var(--pm-text-muted)")
        ui.label("Your photo library is not connected").classes("pm-title")
        ui.label(
            "Plug in your drive or check that the photos folder is accessible."
        ).classes("pm-body").style("color: var(--pm-text-secondary)")
        if ctx.settings.source_path:
            ui.label(f"Expected path: {ctx.settings.source_path}").classes(
                "pm-caption font-mono"
            )
        theme.ghost_button("Change Folder", on_click=on_change_folder)
