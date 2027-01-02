from __future__ import annotations

from nicegui import run, ui

from photomanager.services import share as share_svc
from photomanager.services import sources as sources_svc
from photomanager.ui import activity, theme
from photomanager.ui.components.folder_menu import add_folder, folder_menu
from photomanager.ui.shell import Place, Shell, folder_mark


def settings(shell: Shell, place: Place) -> None:
    ctx = shell.ctx
    with ui.element("div").classes("pm-top"):
        ui.label("Settings").classes("pm-title")
    with ui.element("div").classes("pm-body-area").style("max-width: 760px; display: flex; flex-direction: column; gap: 34px"):
        _folders(shell)

        with _section("Finding things"):
            with _row(
                "People",
                "Groups faces, so you can name people and share their photos." if ctx.settings.find_people
                else "Off. Downloads two small models (39 MB) the first time.",
            ):
                ui.switch(value=ctx.settings.find_people, on_change=lambda e: wants("find_people", e.value)).props('aria-label="Find people"')
            with _row(
                "Tags and search by description",
                "Tags festivals, functions, trips and more, and finds photos you describe." if ctx.settings.find_things
                else "Off. Downloads a picture model (785 MB) the first time.",
            ):
                ui.switch(value=ctx.settings.find_things, on_change=lambda e: wants("find_things", e.value)).props('aria-label="Tag photos"')

        with _section("Look"), _row("Colours", "Light, dark, or the same as your Mac."):
            ui.select(
                {"auto": "Like the Mac", "light": "Light", "dark": "Dark"},
                value={None: "auto", False: "light", True: "dark"}[ctx.settings.dark_mode],
                on_change=lambda e: look(e.value),
            ).classes("w-40")

        with _section("Your library"):
            with _row(
                "Where it is kept",
                "Names, faces, tags, albums and prints are on this Mac, in one library for all folders. "
                "A copy is made every day. Time Machine includes it too.",
            ):
                theme.small_button("Show in Finder", on_click=lambda: share_svc.show_folder(ctx.settings.app_data_dir))
            _duplicates(shell)

    def wants(what: str, on: bool) -> None:
        if on:
            (ctx.work.find_people if what == "find_people" else ctx.work.find_things)()
        else:
            setattr(ctx.settings, what, False)
            ctx.settings.save()
            ctx.runner.stop("people" if what == "find_people" else "look")
        ui.timer(0.1, shell.again, once=True)

    def look(choice: str) -> None:
        value = {"auto": None, "light": False, "dark": True}[choice]
        shell.dark.value = value
        ctx.settings.dark_mode = value
        ctx.settings.save()


def _section(title: str) -> ui.element:
    with ui.element("section").classes("w-full"):
        ui.label(title).classes("pm-heading mb-2")
        return ui.element("div").classes("w-full")


def _row(title: str, text: str) -> ui.element:
    with ui.element("div").classes("pm-setting"):
        with ui.column().classes("grow gap-0"):
            ui.label(title).classes("pm-body-strong")
            ui.label(text).classes("pm-caption pm-wrap")
        return ui.element("div").style("flex: none")


def _folders(shell: Shell) -> None:
    ctx = shell.ctx
    with _section("Photo folders"):
        for source, n in shell.sources():
            last, _ = sources_svc.scan_state(source, "", ctx.settings)
            with ui.element("div").classes("pm-setting"):
                folder_mark(source, 34)
                with ui.column().classes("grow gap-0"):
                    ui.label(source.label).classes("pm-body-strong pm-wrap")
                    state = "" if source.connected else ", not connected"
                    checked = f", checked {activity.when(last.finished_at)}" if last else ", not scanned yet"
                    ui.label(f"{theme.photos(n)}{state}{checked}").classes("pm-caption")
                    ui.label(str(source.path)).classes("pm-caption pm-wrap")

                def check(on: bool, source_id: int = source.id) -> None:
                    sources_svc.set_auto_check(source_id, on, ctx.settings)
                    shell.load()

                ui.switch("Check by itself", value=source.auto_check, on_change=lambda e, c=check: c(e.value)).tooltip(
                    "Looks for new photos when PiqShelf starts and when the drive is connected"
                )
                with theme.icon_button("more_horiz", tooltip="More"), ui.menu():
                    folder_menu(shell, source, "")
        theme.ghost_button("Add a folder", icon="create_new_folder", on_click=lambda: add_folder(shell)).classes("mt-3")


def _duplicates(shell: Shell) -> None:
    repo = shell.ctx.read_repo()
    with _row("Exact copies", "Files with exactly the same contents. PiqShelf shows each photo once.") as action:
        pass

    async def show() -> None:
        found = await run.io_bound(repo.duplicates)
        if found is None:
            return
        with ui.dialog() as dlg, ui.column().classes("pm-panel gap-3").style("width: 680px"):
            extra = sum(len(g) - 1 for g in found)
            ui.label(f"{extra:,} extra {'copies' if extra != 1 else 'copy'} of {theme.photos(len(found))}").classes("pm-heading")
            with ui.element("div").style("max-height: 56vh; overflow-y: auto; width: 100%"):
                for group in found[:300]:
                    with ui.element("div").classes("pm-setting"), ui.column().classes("grow gap-0"):
                        ui.label(group[0].filename).classes("pm-body-strong pm-wrap")
                        for photo in group:
                            ui.label(str(photo.path)).classes("pm-caption pm-wrap")
            ui.button("Close", on_click=dlg.close).classes("self-end")
        dlg.open()

    with action:
        theme.small_button("Show", on_click=show)


