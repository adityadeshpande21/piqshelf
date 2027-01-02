from __future__ import annotations

from nicegui import ui

from photomanager.search.filters import FilterSet, Page
from photomanager.services import photos as photo_svc
from photomanager.ui import media, theme
from photomanager.ui.components.dialogs import ask_text, confirm
from photomanager.ui.pages.wall_page import Action, WallPage
from photomanager.ui.shell import Place, Shell


def albums(shell: Shell, place: Place) -> None:
    repo = shell.ctx.album_repo()

    async def create() -> None:
        name = await ask_text("New album", "", "Create")
        if name:
            shell.go(Place("album", repo.create(name).id))

    with ui.element("div").classes("pm-top"), ui.element("div").classes("pm-bar"):
        ui.label("Albums").classes("pm-title")
        ui.space()
        ui.button("New album", icon="add", on_click=create)
    with ui.element("div").classes("pm-body-area"):
        found = photo_svc.list_albums(repo)
        if not found:
            theme.empty("photo_album", "No albums yet", "Choose some photos anywhere, then press Album.")
            return
        with ui.element("div").classes("pm-cards"):
            for album, n in found:
                cover = next(iter(repo.photos_in(album.id, Page(limit=1))), None)
                with theme.clickable(
                    ui.element("div"), lambda a=album: shell.go(Place("album", a.id)), album.name
                ).classes("pm-card"):
                    with ui.element("div").classes("cover"):
                        if cover is not None:
                            ui.element("img").props(f'src="{media.thumb(cover.id)}" alt="" loading=lazy')
                    with ui.column().classes("gap-0"):
                        ui.label(album.name).classes("name")
                        ui.label(theme.photos(n)).classes("pm-caption")


def album(shell: Shell, place: Place, start: FilterSet | None = None) -> None:
    repo = shell.ctx.album_repo()
    found = repo.get(place.id)
    if found is None:
        shell.go(Place("albums"), remember=False)
        return

    async def rename() -> None:
        name = await ask_text("Change the name", found.name, "Save")
        if name:
            repo.rename(found.id, name)
            shell.again()

    async def delete() -> None:
        if await confirm(f"Delete the album {found.name}?", "Only the album goes. Its photos stay.", "Delete album"):
            repo.delete(found.id)
            shell.go(Place("albums"), remember=False)

    def take_out(ids: list[int]) -> None:
        photo_svc.remove_from_album(found.id, ids, repo)
        ui.notify(f"{theme.photos(len(ids))} taken out of {found.name}")

    def make_print() -> None:
        from photomanager.ui.pages.print_albums import open_new_print_album_dialog

        open_new_print_album_dialog(
            shell.ctx.print_repo(), repo, found.id, lambda: None, lambda i: shell.go(Place("print", i))
        )

    def head() -> None:
        with ui.element("div").classes("pm-head"):
            with ui.element("nav").classes("pm-crumbs"):
                theme.link("Albums", on_click=lambda: shell.go(Place("albums")))
            with ui.row().classes("w-full items-center gap-2 no-wrap"):
                ui.label(found.name).classes("pm-title pm-wrap")
                theme.icon_button("edit", on_click=rename, tooltip="Change the name", small=True)
                ui.space()
                theme.ghost_button("Print", icon="print", on_click=make_print)
                ui.button("Share", icon="ios_share", on_click=share)
                with theme.icon_button("more_horiz", tooltip="More"), ui.menu():
                    ui.menu_item("Delete this album", delete)
            ui.label(theme.photos(repo.count_in(found.id))).classes("pm-sub")

    def share() -> None:
        if page.view is not None and page.view.total:
            shell.pages["share"](shell, shell.ctx.views.ids(page.view), title=found.name)

    page = WallPage(
        shell, FilterSet(album_id=found.id), f"Search in {found.name}", head,
        actions=(Action("Take out", "playlist_remove", take_out),), start=start,
        nothing=lambda: theme.empty("photo_album", "This album is empty", "Choose some photos anywhere, then press Album."),
    )
