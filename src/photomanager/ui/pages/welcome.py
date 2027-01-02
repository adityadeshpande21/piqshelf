from __future__ import annotations

from nicegui import ui

from photomanager.services import sources as sources_svc
from photomanager.ui.native_dialogs import pick_folder
from photomanager.ui.shell import Place, Shell


def welcome(shell: Shell, place: Place) -> None:
    """The first start: one folder, and what to look for in it."""
    settings = shell.ctx.settings

    async def choose() -> None:
        folder = await pick_folder()
        if folder is None:
            return
        try:
            source = sources_svc.add_folder(folder, settings)
        except (ValueError, PermissionError) as exc:
            problem.set_text(str(exc))
            return
        settings.find_people, settings.find_things = bool(people.value), bool(things.value)
        settings.save()
        shell.ctx.work.scan(source.id)
        shell.load()
        shell.go(Place("folder", source.id), remember=False)

    with ui.element("div").classes("pm-empty").style("min-height: 92vh; justify-content: center; gap: 14px"):
        ui.label("Bring your photos together").classes("pm-display")
        ui.label(
            "Choose a folder on this Mac or on a drive. You can add as many folders as you like later. "
            "Your photos are only read, never moved or changed."
        ).classes("pm-body").style("max-width: 52ch; color: var(--pm-text-secondary)")
        with ui.column().classes("gap-3 items-start text-left").style("margin: 14px 0"):
            with ui.column().classes("gap-0"):
                people = ui.checkbox("Find the people in them", value=True)
                ui.label("Downloads two small face models once (39 MB)").classes("pm-caption").style("margin: -6px 0 0 40px")
            with ui.column().classes("gap-0"):
                things = ui.checkbox("Tag festivals, functions and trips, and search by description", value=True)
                ui.label("Downloads a picture model once (785 MB)").classes("pm-caption").style("margin: -6px 0 0 40px")
        ui.button("Choose a folder", icon="create_new_folder", on_click=choose).style("min-height: 42px; padding: 6px 20px")
        ui.label("Everything is worked out on this Mac. No photo ever leaves it unless you share it.").classes("pm-caption")
        problem = ui.label("").classes("pm-body").style("color: var(--pm-favorite)")
