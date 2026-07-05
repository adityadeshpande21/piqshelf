from __future__ import annotations

from collections.abc import Callable

from nicegui import ui

from photomanager.services.context import AppContext


def render_reconnect(ctx: AppContext, on_change_folder: Callable[[], None]) -> None:
    with ui.column().classes("w-full h-screen items-center justify-center gap-6"):
        ui.icon("link_off", size="xl").classes("text-gray-400")
        ui.label("Your photo library is not connected").classes("text-2xl font-semibold text-gray-700")
        ui.label(
            "Plug in your drive or check that the photos folder is accessible."
        ).classes("text-gray-500")
        if ctx.settings.source_path:
            ui.label(f"Expected path: {ctx.settings.source_path}").classes(
                "text-xs text-gray-400 font-mono"
            )
        ui.button("Change Folder", on_click=on_change_folder).props("outline")
