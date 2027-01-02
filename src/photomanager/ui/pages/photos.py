"""All photos, and the page of one folder."""

from __future__ import annotations

from nicegui import run, ui

from photomanager.domain.entities import Folder, Source
from photomanager.domain.enums import ScanMode
from photomanager.search.filters import FilterSet
from photomanager.services import sources as sources_svc
from photomanager.ui import activity, media, theme
from photomanager.ui.components.folder_menu import add_folder, folder_menu, start_scan
from photomanager.ui.pages.wall_page import WallPage
from photomanager.ui.shell import Place, Shell, folder_mark

_FOLDERS_AT_FIRST = 8


def all_photos(shell: Shell, place: Place, start: FilterSet | None = None) -> None:
    def head() -> None:
        away = [(s, n) for s, n in shell.sources() if not s.connected]
        if away:
            with ui.element("div").classes("pm-note").style("margin: 4px 28px 8px"):
                ui.icon("usb_off")
                names = " and ".join(s.label for s, _ in away)
                count = sum(n for _, n in away)
                ui.label(f"{names} {'isn’t' if len(away) == 1 else 'aren’t'} connected, so {theme.photos(count)} can't be shown.")

    def nothing() -> None:
        busy = shell.ctx.runner.is_running()
        with theme.empty(
            "photo_library",
            "Your photos will show up here in a moment" if busy else "No photos yet",
            "PiqShelf is going through your folder." if busy else "Add a folder with photos, on this Mac or on a drive.",
        ):
            if not busy:
                ui.button("Add a folder", icon="create_new_folder", on_click=lambda: add_folder(shell))

    WallPage(shell, FilterSet(), head=head, nothing=nothing, start=start)


def folder(shell: Shell, place: Place, start: FilterSet | None = None) -> None:
    source = shell.source(place.id)
    if source is None:
        shell.go(Place(), remember=False)
        return
    name = place.rel.rstrip("/").rsplit("/", 1)[-1] or source.label

    def head() -> None:
        with ui.element("div").classes("pm-head"):
            if place.rel:
                with ui.element("nav").classes("pm-crumbs"):
                    parts = place.rel.rstrip("/").split("/")
                    theme.link(source.label, on_click=lambda: shell.go(Place("folder", source.id)))
                    for n, part in enumerate(parts[:-1], 1):
                        ui.icon("chevron_right")
                        rel = "/".join(parts[:n]) + "/"
                        theme.link(part, on_click=lambda _, r=rel: shell.go(Place("folder", source.id, r)))
            with ui.row().classes("w-full items-center gap-3 no-wrap"):
                folder_mark(source, 36)
                ui.label(name).classes("pm-title pm-wrap flex-1")
                with ui.row().classes("gap-2 no-wrap"):
                    theme.ghost_button("Scan again", icon="refresh", on_click=lambda: start_scan(shell, source, place.rel))
                    with theme.icon_button("more_horiz", tooltip="More for this folder"), ui.menu():
                        folder_menu(shell, source, place.rel)
            facts = ui.element("div").classes("pm-sub")
        seen: list[object] = [None]

        def draw_facts() -> None:
            runner = shell.ctx.runner
            scanning = runner.has(f"scan:{source.id}:")
            state = (runner.finished, shell.count(source.id, place.rel), scanning)
            if seen[0] == state:
                return
            seen[0] = state
            last, problems = sources_svc.scan_state(source, place.rel, shell.ctx.settings)
            facts.clear()
            with facts:
                ui.label(theme.photos(shell.count(source.id, place.rel)))
                if not source.connected:
                    ui.label("Its drive isn't connected")
                elif scanning:
                    ui.label("Scanning now" if runner.status().label in (source.label, name) else "Waiting to be scanned")
                elif last is None:
                    ui.label("Not scanned yet")
                else:
                    ui.label(f"Checked {activity.when(last.finished_at)}").tooltip(activity.outcome(last))
                if problems:
                    theme.link(
                        f"{problems:,} file{'s' if problems != 1 else ''} couldn't be read",
                        on_click=lambda: activity.open_problems(source, place.rel, shell.ctx),
                    )

        draw_facts()
        ui.timer(2.0, draw_facts)

    def extra() -> None:
        inside = shell.subfolders(source.id, place.rel)
        if inside:
            _folders(shell, source, inside)

    def nothing() -> None:
        busy = shell.ctx.runner.is_running()
        if not source.connected:
            theme.empty("usb_off", f"{source.label} isn't connected", "Plug in its drive to see these photos. Names, tags and albums are kept.")
            return
        with theme.empty(
            "folder_open",
            "Photos show up here as they are found" if busy else "No photos in this folder",
            "" if busy else "If you have just added some, scan the folder again.",
        ):
            if not busy:
                theme.ghost_button("Scan again", icon="refresh", on_click=lambda: start_scan(shell, source, place.rel, ScanMode.NEW))

    WallPage(
        shell, FilterSet(source_id=source.id, folder=place.rel), f"Search in {name}", head, extra, nothing=nothing, start=start
    )


def _folders(shell: Shell, source: Source, inside: list[Folder]) -> None:
    """The folders in this one, each with its newest photo."""
    everything = [False]
    box = ui.element("div").style("padding: 0 28px 20px").classes("w-full")

    async def draw() -> None:
        shown = inside if everything[0] else inside[:_FOLDERS_AT_FIRST]
        covers = await run.io_bound(shell.ctx.views.folder_covers, source.id, [f.rel for f in shown])
        if covers is None or box.is_deleted:
            return
        box.clear()
        with box:
            with ui.element("div").classes("pm-folders"):
                for f in shown:
                    with theme.clickable(
                        ui.element("div"), lambda f=f: shell.go(Place("folder", source.id, f.rel))
                    ).classes("pm-folder"):
                        with ui.element("div").classes("thumb").style(
                            f"background: var(--f{source.color}); color: var(--f{source.color}i)"
                        ):
                            if f.rel in covers and source.connected:
                                ui.element("img").props(f'src="{media.thumb(covers[f.rel])}" alt=""')
                            else:
                                ui.icon("folder")
                        with ui.column().classes("gap-0").style("min-width: 0"):
                            ui.label(f.name).classes("name")
                            ui.label(theme.photos(f.photos)).classes("pm-caption")
            if len(inside) > _FOLDERS_AT_FIRST:
                theme.link(
                    "Show fewer folders" if everything[0] else f"Show all {len(inside):,} folders", on_click=toggle
                ).classes("mt-3")

    async def toggle() -> None:
        everything[0] = not everything[0]
        await draw()

    ui.timer(0, draw, once=True)
