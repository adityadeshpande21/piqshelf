from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from nicegui import app, ui

from photomanager.services import lifecycle as svc
from photomanager.services.context import AppContext


def render_onboarding(ctx: AppContext, on_done: Callable[[], None]) -> None:
    with ui.column().classes("w-full h-screen items-center justify-center gap-8"):
        ui.icon("photo_library", size="xl").classes("text-indigo-500")
        ui.label("Welcome to PiqShelf").classes("text-3xl font-bold text-gray-800")
        ui.label(
            "Point PiqShelf at your photos folder and your library will be ready in minutes."
        ).classes("text-gray-500 text-center max-w-md")

        status_label = ui.label("").classes("text-red-500 text-sm")

        async def pick_folder() -> None:
            try:
                result = await app.native.main_window.create_file_dialog(
                    allow_multiple=False, directory=True
                )
                if not result:
                    return
                folder = Path(result[0] if isinstance(result, list) else result)
            except Exception:
                folder_str = await ui.run_javascript(
                    'prompt("Enter photos folder path:")'
                )
                if not folder_str:
                    return
                folder = Path(folder_str)

            try:
                svc.choose_source(folder, ctx.settings)
            except (ValueError, PermissionError) as exc:
                status_label.set_text(str(exc))
                return

            repo = ctx.write_repo()
            svc.start_indexing(ctx.settings, repo, ctx.tagger, ctx.runner)
            on_done()

        ui.button("Choose Photos Folder", on_click=pick_folder).props(
            "color=indigo size=lg"
        )
