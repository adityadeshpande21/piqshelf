from __future__ import annotations

from collections.abc import Callable

from nicegui import ui

from photomanager.services import lifecycle as svc
from photomanager.services.context import AppContext
from photomanager.ui.native_dialogs import pick_folder as _pick_folder


def render_onboarding(ctx: AppContext, on_done: Callable[[], None]) -> None:
    with ui.column().classes("w-full h-screen items-center justify-center gap-8").style(
        "background: var(--pm-app-bg)"
    ):
        ui.icon("photo_library", size="xl").style("color: var(--pm-accent)")
        ui.label("Welcome to PiqShelf").classes("pm-display")
        ui.label(
            "Point PiqShelf at your photos folder and your library will be ready in minutes."
        ).classes("pm-body text-center max-w-md").style("color: var(--pm-text-secondary)")

        status_label = ui.label("").classes("pm-caption").style("color: var(--pm-accent-text)")

        async def pick_folder() -> None:
            folder = await _pick_folder()
            if folder is None:
                return

            try:
                svc.choose_source(folder, ctx.settings)
            except (ValueError, PermissionError) as exc:
                status_label.set_text(str(exc))
                return

            repo = ctx.write_repo()
            svc.start_indexing(ctx.settings, repo, ctx.tagger, ctx.runner)
            on_done()

        ui.button("Choose Photos Folder", on_click=pick_folder).props("size=lg")
