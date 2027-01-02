"""Everything that can be done with a folder, in the sidebar and on the folder's page."""

from __future__ import annotations

from typing import TYPE_CHECKING

from nicegui import ui

from photomanager.domain.entities import Source
from photomanager.domain.enums import ScanMode
from photomanager.services import share as share_svc
from photomanager.services import sources as sources_svc
from photomanager.ui.components.dialogs import ask_text, confirm
from photomanager.ui.native_dialogs import pick_folder

if TYPE_CHECKING:
    from photomanager.ui.shell import Shell


def start_scan(shell: Shell, source: Source, rel: str = "", mode: ScanMode = ScanMode.NEW) -> None:
    name = rel.rstrip("/").rsplit("/", 1)[-1] or source.label
    if not source.connected:
        ui.notify(f"{source.label} isn't connected. Plug in its drive first.")
        return
    busy = shell.ctx.runner.is_running()
    if shell.ctx.work.scan(source.id, rel, mode):
        ui.notify(f"{name} is next" if busy else f"Scanning {name}")
    else:
        ui.notify(f"{name} is already waiting to be scanned")
    shell.activity.refresh()


def folder_menu(shell: Shell, source: Source, rel: str) -> None:
    """Call inside a ui.menu."""
    settings = shell.ctx.settings

    def again(people: bool = False, tags: bool = False) -> None:
        if people and not settings.find_people or tags and not settings.find_things:
            from photomanager.ui.shell import Place

            shell.go(Place("people" if people else "tags"))
            return
        shell.ctx.work.again(source.id, rel, people, tags)
        ui.notify("Finding people again. The names you gave stay." if people else "Working out the tags again. Your own stay.")
        shell.activity.refresh()

    def reveal() -> None:
        if not share_svc.reveal(source.path / rel):
            ui.notify("This folder isn't connected right now")

    async def rename() -> None:
        name = await ask_text("Name in the sidebar", source.label, "Rename", "The folder itself keeps its name.")
        if name:
            sources_svc.rename_folder(source.id, name, settings)
            shell.load()
            shell.again()

    async def toggle() -> None:
        sources_svc.set_auto_check(source.id, not source.auto_check, settings)
        await shell.refresh()

    async def forget() -> None:
        if not await confirm(
            f"Stop using {source.label}?",
            "PiqShelf forgets the tags, albums, favourites and names in these photos. "
            "The photos themselves stay exactly where they are.",
            "Stop using it",
        ):
            return
        shell.ctx.runner.stop(f"scan:{source.id}:")
        sources_svc.remove_folder(source.id, settings)
        shell.ctx.work.find_events()
        shell.load()
        from photomanager.ui.shell import Place

        shell.go(Place("photos") if shell.sources() else Place("welcome"), remember=False)

    ui.menu_item("Scan for new photos", lambda: start_scan(shell, source, rel))
    ui.menu_item("Read every photo again", lambda: start_scan(shell, source, rel, ScanMode.ALL))
    ui.menu_item("Find people again", lambda: again(people=True))
    ui.menu_item("Work out tags again", lambda: again(tags=True))
    ui.separator().classes("my-1")
    ui.menu_item("Show in Finder", reveal)
    if not rel:
        ui.menu_item("Rename in the sidebar", rename)
        ui.menu_item("Don't check by itself" if source.auto_check else "Check by itself", toggle)
        ui.separator().classes("my-1")
        ui.menu_item("Stop using this folder", forget)


async def add_folder(shell: Shell) -> None:
    from photomanager.ui.shell import Place

    folder = await pick_folder()
    if folder is None:
        return
    try:
        source = sources_svc.add_folder(folder, shell.ctx.settings)
    except (ValueError, PermissionError) as exc:
        ui.notify(str(exc), type="warning")
        return
    shell.ctx.work.scan(source.id)
    shell.load()
    shell.go(Place("folder", source.id))
