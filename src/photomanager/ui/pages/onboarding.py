from __future__ import annotations

from collections.abc import Callable

from nicegui import ui

from photomanager.services import lifecycle as svc
from photomanager.services import sources as sources_svc
from photomanager.services.context import AppContext
from photomanager.ui.native_dialogs import pick_folder as _pick_folder


def render_onboarding(ctx: AppContext, on_done: Callable[[], None]) -> None:
    with ui.column().classes("w-full h-screen items-center justify-center gap-8").style(
        "background: var(--pm-app-bg)"
    ):
        ui.icon("photo_library", size="xl").style("color: var(--pm-accent)")
        ui.label("Welcome to PiqShelf").classes("pm-display")
        ui.label(
            "Choose a folder of photos, on this Mac or on a drive. You can add more folders later."
        ).classes("pm-body text-center max-w-md").style("color: var(--pm-text-secondary)")

        status_label = ui.label("").classes("pm-caption").style("color: var(--pm-accent-text)")

        async def pick_folder() -> None:
            folder = await _pick_folder()
            if folder is None:
                return

            try:
                sources_svc.add_folder(folder, ctx.settings)
            except (ValueError, PermissionError) as exc:
                status_label.set_text(str(exc))
                return

            ctx.settings.find_people = bool(want_people.value)
            ctx.settings.save()
            repo = ctx.write_repo()
            svc.start_indexing(ctx.settings, repo, ctx.tagger, ctx.runner, ctx.face_finder)
            on_done()

        want_people = ui.checkbox("Find people too", value=True)
        ui.label(
            "Faces are found and compared on this Mac only. The first time, this downloads two "
            "small face models (39 MB)."
        ).classes("pm-caption text-center max-w-md").style("margin-top: -22px")
        ui.button("Choose Photos Folder", on_click=pick_folder).props("size=lg")
