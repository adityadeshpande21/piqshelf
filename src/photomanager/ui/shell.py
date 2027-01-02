"""The window: a sidebar that never goes away, one page beside it, and a way back."""

from __future__ import annotations

from collections.abc import Callable
from contextlib import closing
from dataclasses import dataclass

from nicegui import run, ui

from photomanager.domain.entities import Folder, Source
from photomanager.search.filters import FilterSet
from photomanager.services import people as people_svc
from photomanager.services import sources as sources_svc
from photomanager.services.context import AppContext
from photomanager.services.views import Choices, folders_in, photos_in
from photomanager.ui import activity, theme
from photomanager.ui.components.folder_menu import add_folder, folder_menu


@dataclass(frozen=True)
class Place:
    """A page of the app. `id` is a folder, person, tag, album or event; `rel` a folder in it."""

    kind: str = "photos"
    id: int = 0
    rel: str = ""

    def __str__(self) -> str:
        return f"{self.kind}:{self.id}:{self.rel}"

    @classmethod
    def read(cls, text: str) -> Place:
        kind, _, rest = text.partition(":")
        number, _, rel = rest.partition(":")
        return cls(kind, int(number), rel) if number.isdigit() else cls()


NAV = (
    ("photos", "photo_library", "All photos"),
    ("events", "celebration", "Events"),
    ("people", "groups", "People"),
    ("tags", "sell", "Tags"),
    ("albums", "photo_album", "Albums"),
    ("prints", "print", "Print"),
)
_PARENT = {"person": "people", "event": "events", "tag": "tags", "album": "albums", "print": "prints"}
# Pages that make sense to open again when the app starts.
_LASTING = {"photos", "events", "people", "tags", "albums", "prints", "folder", "person", "event", "tag", "album"}


class Shell:
    def __init__(self, ctx: AppContext, dark: ui.dark_mode) -> None:
        self.ctx, self.dark = ctx, dark
        self.place = Place()
        self.pages: dict[str, Callable[..., None]] = {}
        self._before: list[Place] = []
        self._open: set[tuple[int, str]] = set()
        self._sources: list[tuple[Source, int]] = []
        self._counts: dict[int, dict[str, int]] = {}
        self._to_name = 0
        self._choices: Choices | None = None
        self._seen = -1

        with ui.element("div").classes("pm-frame") as self.frame:
            self.side = ui.element("nav").classes("pm-side")
            self.page = ui.element("main").classes("pm-scroll")
        self.overlay = ui.element("div")
        self.page.on(
            "scroll", js_handler="(e) => e.target.classList.toggle('scrolled', e.target.scrollTop > 6)"
        )
        with self.side:
            with ui.element("div").classes("pm-brand"):
                ui.html(_MARK, sanitize=False)
                ui.label("PiqShelf")
            self._list = ui.element("div").classes("pm-side-list")
            with ui.element("div").classes("pm-side-foot"):
                self.activity = activity.Strip(ctx, self.open_activity)
                self._settings = self._nav("settings", "settings", "Settings")
        ui.timer(2.0, self._watch)

    # ---- going places ----

    def go(self, place: Place, start: FilterSet | None = None, remember: bool = True) -> None:
        if remember and place != self.place:
            self._before = [*self._before[-30:], self.place]
        self.place = place
        if place.kind in _LASTING and self.ctx.settings.last_place != str(place):
            self.ctx.settings.last_place = str(place)
            self.ctx.settings.save()
        if place.kind == "folder":  # show where it is in the sidebar
            parts = place.rel.rstrip("/").split("/") if place.rel else []
            self._open.update((place.id, "".join(f"{p}/" for p in parts[:n])) for n in range(len(parts)))
        self.overlay.clear()
        self.page.clear()
        self.page.run_method("scrollTo", 0, 0)
        self.page.classes(remove="scrolled")
        alone = place.kind == "welcome"  # nothing to go to yet
        self.frame.classes(add="alone" if alone else None, remove=None if alone else "alone")
        self.draw_side()
        with self.page:
            self.pages[place.kind](self, place, start) if start else self.pages[place.kind](self, place)

    def back(self) -> None:
        """To the page before, or to the list this page belongs to."""
        target = self._before.pop() if self._before else Place(_PARENT.get(self.place.kind, "photos"))
        self.go(target, remember=False)

    def again(self) -> None:
        self.go(self.place, remember=False)

    def open_activity(self) -> None:
        activity.open_drawer(self)

    # ---- the sidebar ----

    def sources(self) -> list[tuple[Source, int]]:
        return self._sources

    def source(self, source_id: int) -> Source | None:
        return next((s for s, _ in self._sources if s.id == source_id), None)

    def subfolders(self, source_id: int, rel: str) -> list[Folder]:
        return folders_in(self._counts, source_id, rel)

    def count(self, source_id: int, rel: str = "") -> int:
        return photos_in(self._counts, source_id, rel)

    def load(self) -> None:
        """Reads what the sidebar shows. Quick, also for a very large library."""
        self._sources = sources_svc.list_folders(self.ctx.settings)
        self._counts = self.ctx.views.folder_counts()
        with closing(self.ctx.people_repo()._conn) as conn:
            self._to_name = people_svc.to_name(conn) if self.ctx.settings.find_people else 0

    def _nav(self, kind: str, icon: str, label: str, count: str = "", badge: str = "") -> ui.element:
        here = _PARENT.get(self.place.kind, self.place.kind) == kind
        with theme.clickable(ui.element("div"), lambda: self.go(Place(kind))).classes(
            "pm-nav on" if here else "pm-nav"
        ) as row:
            ui.icon(icon)
            ui.label(label).classes("name")
            if badge:
                ui.label(badge).classes("pm-badge")
            elif count:
                ui.label(count).classes("count")
        return row

    def draw_side(self) -> None:
        self._settings.classes(add="on" if self.place.kind == "settings" else None, remove=None if self.place.kind == "settings" else "on")
        self._list.clear()
        with self._list:
            here = sum(n for s, n in self._sources if s.connected)
            for kind, icon, label in NAV:
                self._nav(
                    kind, icon, label,
                    count=f"{here:,}" if kind == "photos" and here else "",
                    badge=f"{min(self._to_name, 99)} to name" if kind == "people" and self._to_name else "",
                )
            with ui.element("div").classes("pm-side-head"):
                ui.label("Folders")
                theme.icon_button("add", on_click=lambda: add_folder(self), tooltip="Add a folder", small=True)
            for source, _ in self._sources:
                self._branch(source, "", source.label, 0)

    def _branch(self, source: Source, rel: str, name: str, depth: int) -> None:
        inside = self.subfolders(source.id, rel)
        key = (source.id, rel)
        opened = key in self._open

        def twist() -> None:
            self._open.symmetric_difference_update({key})
            self.draw_side()

        place = Place("folder", source.id, rel)
        with theme.clickable(ui.element("div"), lambda: self.go(place)).classes("pm-nav").style(
            f"padding-left: {8 + depth * 16}px"
        ) as row:
            if self.place == place:
                row.classes("on")
            if not source.connected:
                row.classes("away")
            with ui.element("button").classes("pm-twist" + (" open" if opened else "") + ("" if inside else " none")).props(
                f'aria-label="{"Close" if opened else "Open"} {name.replace(chr(34), "")}"'
            ).on("click.stop", twist):
                ui.icon("chevron_right")
            if depth == 0:
                folder_mark(source)
            ui.label(name).classes("name").tooltip(str(source.path / rel)).props("delay=700")
            count = self.count(source.id, rel)
            ui.label(f"{count:,}" if source.connected or depth else "Away").classes("count swap")
            with theme.icon_button("more_horiz", small=True).classes("pm-more").props('aria-label="More"').on(
                "click.stop", lambda: None
            ), ui.menu():
                folder_menu(self, source, rel)
        if opened:
            for folder in inside:
                self._branch(source, folder.rel, folder.name, depth + 1)

    # ---- keeping up ----

    def choices(self) -> Choices:
        """What can be searched for. Read again after something was scanned."""
        if self._choices is None:
            self._choices = self.ctx.views.choices()
        return self._choices

    def forget_choices(self) -> None:
        self._choices = None

    async def refresh(self) -> None:
        await run.io_bound(self.load)
        self.forget_choices()
        self.draw_side()

    async def _watch(self) -> None:
        if self._seen != self.ctx.runner.finished:
            self._seen = self.ctx.runner.finished
            await self.refresh()
        elif self.ctx.runner.is_running() and activity.is_scanning(self.ctx):
            before = self._counts
            await run.io_bound(self.load)
            if before != self._counts:
                self.draw_side()


def folder_mark(source: Source, size: int = 24) -> ui.element:
    """The folder in its own colour. A folder on a drive that is away has none."""
    here = source.connected
    with ui.element("span").classes("pm-folder-mark").style(
        f"width: {size}px; height: {size}px; "
        + (f"background: var(--f{source.color}); color: var(--f{source.color}i)" if here else "color: var(--pm-text-muted)")
    ) as mark:
        ui.icon("folder" if here else "usb_off").style(f"font-size: {round(size * 0.68)}px")
    return mark


# Four photos standing on a shelf, in the colours of the first four folders.
_MARK = """<svg width="27" height="27" viewBox="0 0 27 27" aria-hidden="true">
<rect x="2" y="6" width="5" height="15" rx="1.2" fill="var(--f0i)"/><rect x="8.2" y="3" width="5" height="18" rx="1.2" fill="var(--f3i)"/>
<rect x="14.4" y="8" width="5" height="13" rx="1.2" fill="var(--f4i)"/><rect x="20.2" y="5.6" width="4.6" height="15.6" rx="1.2" fill="var(--f2i)" transform="rotate(8 22 21)"/>
<rect x="1" y="22.4" width="25" height="2" rx="1" fill="var(--pm-text)"/></svg>"""
