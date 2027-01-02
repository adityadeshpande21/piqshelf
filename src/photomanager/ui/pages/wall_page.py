"""The page most others are made of: a search box, filters, photos, and what can be done with
the chosen ones."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from nicegui import run, ui

from photomanager.domain.enums import JobKind
from photomanager.search.filters import FilterSet, Sort
from photomanager.services import photos as photo_svc
from photomanager.services import tags as tags_svc
from photomanager.services.views import View
from photomanager.ui import theme
from photomanager.ui.components.dialogs import ask_text, pick_album
from photomanager.ui.components.photo_wall import PhotoWall
from photomanager.ui.components.search_bar import FilterChips, SearchBar
from photomanager.ui.components.viewer import open_viewer
from photomanager.ui.shell import Shell

_SORTS = {
    Sort.NEWEST: "Newest first",
    Sort.OLDEST: "Oldest first",
    Sort.ADDED: "Last added first",
    Sort.NAME: "By file name",
}
_SIZES = {130: "Small", 200: "Medium", 300: "Large"}


@dataclass(frozen=True)
class Action:
    """Something to do with the chosen photos, only on this page."""

    label: str
    icon: str
    run: Callable[[list[int]], None]


class WallPage:
    def __init__(
        self,
        shell: Shell,
        base: FilterSet,
        hint: str = "Search people, places, tags or what a photo shows",
        head: Callable[[], object] | None = None,
        extra: Callable[[], object] | None = None,
        actions: tuple[Action, ...] = (),
        nothing: Callable[[], object] | None = None,
        start: FilterSet | None = None,
    ) -> None:
        self.shell, self.base, self.filters = shell, base, start or base
        self._actions, self._nothing = actions, nothing
        self.view: View | None = None
        self.wall: PhotoWall | None = None
        self._seen = shell.ctx.runner.finished

        with ui.element("div").classes("pm-top"):
            with ui.element("div").classes("pm-bar").style("flex-wrap: nowrap"):
                SearchBar(shell, hint, lambda: self.filters, self.narrow)
                ui.space()
                self._count = ui.label("").classes("pm-caption").style("white-space: nowrap")
                self._view_menu()
            self._chips = FilterChips(shell, base, lambda: self.filters, self.narrow)
        self._head = ui.element("div").classes("w-full")
        with self._head:
            if head is not None:
                head()
        self._extra = ui.element("div").classes("w-full")
        with self._extra:
            if extra is not None:
                extra()
        self._extra.set_visibility(not self.filters.narrowed or self.filters == base)
        self.area = ui.element("div").classes("pm-body-area")
        with shell.overlay:
            self._bar = ui.element("div").classes("pm-actions")
        self._bar.set_visibility(False)
        ui.timer(0, self.load, once=True)
        ui.timer(3.0, self._watch)

    # ---- what is shown ----

    def narrow(self, filters: FilterSet) -> None:
        self.filters = filters
        self.shell.page.run_method("scrollTo", 0, 0)
        ui.timer(0, self.load, once=True)

    async def load(self) -> None:
        wanted = self.filters
        if wanted.semantic_query:
            self._count.set_text("Looking…")
        view = await run.io_bound(self.shell.ctx.views.show, wanted)
        if view is None or wanted is not self.filters or self.area.is_deleted:
            return
        self.view = view
        narrowed = wanted.narrowed and wanted.but(sort=self.base.sort) != self.base
        self._extra.set_visibility(not narrowed)
        self._count.set_text(f"{view.total:,} found" if narrowed and view.total else "")
        await self._chips.draw()
        if view.total and self.wall is not None and not self.wall.is_deleted:
            self.wall.show(view)
            return
        self.wall = None
        self.area.clear()
        with self.area:
            if view.total:
                self.wall = PhotoWall(view, self.shell.ctx.settings.row_height, self._open, self._pick)
            elif narrowed:
                with theme.empty("search_off", "No photos fit all of this", "Take away a filter, or try another word."):
                    theme.ghost_button(
                        "Show everything here", on_click=lambda: self.narrow(self.base.but(sort=self.filters.sort))
                    )
            elif self._nothing is not None:
                self._nothing()
            else:
                theme.empty("photo_library", "No photos here yet")

    async def _watch(self) -> None:
        """New photos show up while a scan runs, but never while some are being chosen."""
        runner = self.shell.ctx.runner
        ended = self._seen != runner.finished
        early = runner.is_running() and runner.status().kind is JobKind.SCAN and (self.view is None or self.view.total < 400)
        if (ended or early) and not (self.wall and self.wall.picked):
            self._seen = runner.finished
            fresh = await run.io_bound(self.shell.ctx.views.show, self.filters) if not self.filters.semantic_query else None
            if fresh is not None and self.view is not None and (
                [(s.key, s.count) for s in fresh.sections] != [(s.key, s.count) for s in self.view.sections]
            ):
                await self.load()

    def _open(self, index: int, _: int) -> None:
        if self.view is not None:
            open_viewer(self.shell, self.view, index, self.wall)

    def _view_menu(self) -> None:
        settings = self.shell.ctx.settings

        def size(height: int) -> None:
            settings.row_height = height
            settings.save()
            if self.wall is not None:
                self.wall.resize(height)

        with theme.icon_button("tune", tooltip="Order and size"), ui.menu(), ui.element("div").classes("pm-pick").style("min-width: 190px; max-height: none"):
            for sort, name in _SORTS.items():
                if sort is Sort.NAME and self.base.source_id is None:
                    continue
                ui.menu_item(name, lambda s=sort: self.narrow(self.filters.but(sort=s)))
            ui.separator().classes("my-1")
            for height, name in _SIZES.items():
                ui.menu_item(f"{name} photos", lambda h=height: size(h))
            ui.separator().classes("my-1")
            ui.menu_item("Select all", lambda: self.wall.choose_all() if self.wall else None)

    # ---- the chosen photos ----

    def _pick(self, ids: list[int]) -> None:
        self._bar.set_visibility(bool(ids))
        self._bar.clear()
        if not ids:
            return
        with self._bar:
            ui.label(f"{len(ids):,} selected").classes("count")
            self._do("Share", "ios_share", lambda: self._share())
            self._do("Album", "photo_album", self._to_album)
            self._do("Tag", "sell", self._tag)
            self._do("Favourite", "favorite_border", self._favorite)
            for action in self._actions:
                self._do(action.label, action.icon, lambda a=action: self._run(a))
            ui.button(icon="close", on_click=self.clear).props('flat aria-label="Clear the selection"').classes(remove="pm-btn")

    @staticmethod
    def _do(label: str, icon: str, what: Callable[[], object]) -> None:
        ui.button(label, icon=icon, on_click=what).props("flat").classes(remove="pm-btn")

    def picked(self) -> list[int]:
        return list(self.wall.picked) if self.wall else []

    def clear(self) -> None:
        if self.wall is not None:
            self.wall.clear_choice()

    def _run(self, action: Action) -> None:
        action.run(self.picked())
        self.clear()
        ui.timer(0, self.load, once=True)

    def _share(self) -> None:
        self.shell.pages["share"](self.shell, self.picked())

    async def _to_album(self) -> None:
        ids = self.picked()
        albums = self.shell.ctx.album_repo()
        chosen = await pick_album([(a.id, a.name, n) for a, n in albums.list_all()])
        if chosen is None:
            return
        album = albums.create(chosen) if isinstance(chosen, str) else albums.get(chosen)
        if album is not None:
            await run.io_bound(photo_svc.add_to_album, album.id, ids, albums)
            ui.notify(f"{theme.photos(len(ids))} added to {album.name}")
            self.clear()

    async def _tag(self) -> None:
        ids = self.picked()
        tags = self.shell.ctx.tag_repo()
        name = await ask_text(
            f"Tag {theme.photos(len(ids))}", yes="Add tag", suggestions=[t.name for t in tags.every()],
        )
        if name:
            await run.io_bound(tags_svc.apply, ids, [name], [], tags)
            self.shell.forget_choices()
            ui.notify(f"{theme.photos(len(ids))} tagged {name}")
            self.clear()
            await self.load()

    async def _favorite(self) -> None:
        ids = self.picked()
        await run.io_bound(photo_svc.set_favorite_many, ids, True, self.shell.ctx.write_repo())
        if self.wall is not None:
            for photo_id in ids[:2000]:
                self.wall.set_favorite(photo_id, True)
        self.clear()
