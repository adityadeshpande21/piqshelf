"""One box for everything: people, tags, places, years, folders, events, and what a photo shows."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from datetime import date
from typing import TYPE_CHECKING

from nicegui import run, ui
from nicegui.events import GenericEventArguments

from photomanager.search.filters import DateRange, FilterSet
from photomanager.services.views import Suggestion
from photomanager.ui import theme

if TYPE_CHECKING:
    from photomanager.ui.shell import Shell

_ICONS = {
    "person": "person", "tag": "sell", "place": "place", "folder": "folder", "event": "celebration",
    "year": "calendar_today", "looks": "image_search", "words": "description",
}


Rows = Sequence[tuple[str, str, bool, Callable[..., None]]]  # name, count, chosen, what to do


class SearchBar:
    def __init__(
        self, shell: Shell, hint: str, filters: Callable[[], FilterSet], on_change: Callable[[FilterSet], None]
    ) -> None:
        self._shell, self._filters, self._change = shell, filters, on_change
        self._found: list[Suggestion] = []
        self._rows: list[ui.element] = []
        self._at = -1
        with ui.element("div").classes("pm-search"):
            self._field = ui.input(placeholder=hint).props('borderless clearable clear-icon="close" autocomplete=off').props(
                remove="outlined"
            ).classes("w-full").props(f'aria-label="{hint}"')
            with self._field.add_slot("prepend"):
                ui.icon("search")
            self._list = ui.element("div").classes("pm-found")
        self._list.set_visibility(False)
        self._field.on_value_change(self._typed)
        for key, step in (("down", 1), ("up", -1)):
            self._field.on(f"keydown.{key}.prevent", lambda _, s=step: self._move(s))
        self._field.on("keydown.enter", self._enter)
        self._field.on("keydown.esc", lambda: self._close())
        self._field.on("blur", lambda: ui.timer(0.25, self._close, once=True))

    def _described(self) -> bool:
        return self._shell.ctx.settings.find_things and self._shell.ctx.work.model.is_ready()

    async def _typed(self) -> None:
        text = (self._field.value or "").strip()
        if not text:
            self._close()
            return
        choices = await run.io_bound(self._shell.choices)
        if choices is None or text != (self._field.value or "").strip():
            return
        self._found = self._shell.ctx.views.suggest(text, choices, self._described())
        self._at = -1
        self._list.clear()
        self._rows = []
        with self._list:
            for s in self._found:
                row = ui.element("div").classes("pm-nav").on("mousedown.prevent", lambda _, s=s: self._take(s))
                with row:
                    ui.icon(_ICONS[s.kind])
                    ui.label(f"“{s.label}”" if s.kind in ("looks", "words") else s.label).classes("name")
                    if s.note:
                        ui.label(s.note).classes("count")
                self._rows.append(row)
        self._list.set_visibility(True)

    def _move(self, step: int) -> None:
        if not self._rows or not self._list.visible:
            return
        if self._at >= 0:
            self._rows[self._at].classes(remove="at")
        self._at = (self._at + step) % len(self._rows)
        self._rows[self._at].classes(add="at")

    def _close(self) -> None:
        if not self._list.is_deleted:
            self._list.set_visibility(False)

    def _clear(self) -> None:
        self._close()
        self._field.set_value("")

    async def _enter(self, _: GenericEventArguments) -> None:
        text = (self._field.value or "").strip()
        if not text:
            return
        if self._at >= 0:
            self._take(self._found[self._at])
            return
        choices = await run.io_bound(self._shell.choices)
        if choices is None:
            return
        known, rest = self._shell.ctx.views.understand(text, choices, self._described())
        now = self._filters()
        new = now.but(
            people=[*now.people, *(p for p in known.people if p not in now.people)],
            tags=[*now.tags, *(t for t in known.tags if t not in now.tags)],
            place=known.place or now.place,
            date_range=known.date_range or now.date_range,
        )
        if rest:
            new = new.but(semantic_query=rest) if self._described() else new.but(words=rest)
        self._clear()
        self._change(new)

    def _take(self, s: Suggestion) -> None:
        from photomanager.ui.shell import Place

        now = self._filters()
        self._clear()
        if s.kind == "folder":
            source, _, rel = s.value.partition(":")
            self._shell.go(Place("folder", int(source), rel))
        elif s.kind == "event":
            self._shell.go(Place("event", int(s.value)))
        elif s.kind == "person":
            self._change(now.but(people=[*now.people, int(s.value)]))
        elif s.kind == "tag":
            self._change(now.but(tags=[*now.tags, s.value]))
        elif s.kind == "place":
            self._change(now.but(place=s.value))
        elif s.kind == "year":
            self._change(now.but(date_range=DateRange(date(int(s.value), 1, 1), date(int(s.value), 12, 31))))
        elif s.kind == "looks":
            self._change(now.but(semantic_query=s.value, words=None))
        else:
            self._change(now.but(words=s.value, semantic_query=None))


class FilterChips:
    """What can narrow a page down, and what does. A chip that is in use says with what."""

    def __init__(
        self, shell: Shell, base: FilterSet, filters: Callable[[], FilterSet], on_change: Callable[[FilterSet], None]
    ) -> None:
        self._shell, self._base, self._filters, self._change = shell, base, filters, on_change
        self._row = ui.element("div").classes("pm-bar").style("gap: 7px")

    async def draw(self) -> None:
        choices = await run.io_bound(self._shell.choices)
        if choices is None or self._row.is_deleted:
            return
        f, base = self._filters(), self._base
        names = {i: name for i, name, _ in choices.people}
        people = [p for p in f.people if p not in base.people]
        tags = [t for t in f.tags if t not in base.tags]
        self._row.clear()
        with self._row:
            if choices.people:
                self._menu(
                    "People", "person", ", ".join(names.get(p, "") for p in people),
                    [(name, f"{n:,}", p in f.people, lambda p=p: self._toggle("people", p)) for p, name, n in choices.people if p not in base.people],
                    "Choose two or more to see them together",
                )
            if choices.years:
                self._years(choices.years)
            if choices.places:
                self._menu(
                    "Place", "place", f.place or "",
                    [(p, f"{n:,}", f.place == p, lambda p=p: self._one("place", p)) for p, n in choices.places],
                )
            if choices.tags:
                self._menu(
                    "Tags", "sell", ", ".join(tags),
                    [
                        (f"{name}  {other}" if other else name, f"{n:,}", name in f.tags, lambda t=name: self._toggle("tags", t))
                        for name, other, n in choices.tags if name not in base.tags
                    ],
                )
            if choices.cameras:
                self._menu(
                    "Camera", "photo_camera", f.camera or "",
                    [(c, f"{n:,}", f.camera == c, lambda c=c: self._one("camera", c)) for c, n in choices.cameras],
                )
            fav = theme.chip_button(
                "Favourites", icon="favorite" if f.favorite_only else "favorite_border",
                on_click=lambda: self._change(self._filters().but(favorite_only=not f.favorite_only)),
            ).props(f'aria-pressed={"true" if f.favorite_only else "false"}')
            if f.favorite_only:
                fav.classes("on favorite")
            for text, name in ((f.semantic_query, "semantic_query"), (f.words, "words")):
                if text:
                    theme.chip_button(
                        f"“{text}”", icon="close", on_click=lambda n=name: self._change(self._filters().but(**{n: None}))
                    ).classes("on").props('aria-label="Remove these words"')
            if f.narrowed and f != base:
                theme.link("Clear", on_click=lambda: self._change(base.but(sort=self._filters().sort))).classes("ml-1")

    def _toggle(self, field: str, value: int | str) -> None:
        now = list(getattr(self._filters(), field))
        now.remove(value) if value in now else now.append(value)
        self._change(self._filters().but(**{field: now}))

    def _one(self, field: str, value: str) -> None:
        now = getattr(self._filters(), field)
        self._change(self._filters().but(**{field: None if now == value else value}))

    def _menu(
        self, name: str, icon: str, value: str, rows: Rows, note: str = ""
    ) -> None:
        shown = value if len(value) <= 34 else value[:32] + "…"
        with theme.chip_button(shown or name, icon=icon).props('aria-haspopup="menu"') as chip:
            if value:
                chip.classes("on").tooltip(f"{name}: {value}")
            with ui.menu():
                _searchable(rows, note)

    def _years(self, years: list[tuple[int, int]]) -> None:
        now = self._filters().date_range
        label = ""
        if now and now.start and now.end:
            a, b = now.start, now.end
            whole = (a.month, a.day, b.month, b.day) == (1, 1, 12, 31)
            label = (
                str(a.year) if whole and a.year == b.year
                else f"{a:%B %Y}" if (a.year, a.month, a.day) == (b.year, b.month, 1) and (b.replace(day=b.day)).month == a.month and b.day >= 28
                else f"{a.day} {a:%b %Y} to {b.day} {b:%b %Y}"
            )

        def pick(start: date | None, end: date | None) -> None:
            self._change(self._filters().but(date_range=DateRange(start, end) if start or end else None))

        rows = [
            (str(y), f"{n:,}", label == str(y), lambda y=y: pick(None, None) if label == str(y) else pick(date(y, 1, 1), date(y, 12, 31)))
            for y, n in years
        ]
        with theme.chip_button(label or "Date", icon="calendar_today").props('aria-haspopup="menu"') as chip:
            if label:
                chip.classes("on")
            with ui.menu() as menu:
                _searchable(rows, "")
                with ui.row().classes("items-end gap-2 no-wrap p-2"):
                    first = ui.input("From", value=str(now.start) if now and now.start else "").props("type=date stack-label").classes("w-36")
                    last = ui.input("To", value=str(now.end) if now and now.end else "").props("type=date stack-label").classes("w-36")

                    def between() -> None:
                        a = date.fromisoformat(first.value) if first.value else None
                        b = date.fromisoformat(last.value) if last.value else None
                        menu.close()
                        pick(*sorted((a, b))) if a and b else pick(a, b)

                    theme.small_button("Show", on_click=between)


def _searchable(rows: Rows, note: str) -> None:
    """A list to choose from, with a box to narrow it down when it is long."""
    if note:
        ui.label(note).classes("pm-caption px-2 py-1")
    shown = ui.element("div").classes("pm-pick")

    def draw(wanted: str = "") -> None:
        shown.clear()
        fits = [r for r in rows if wanted.casefold() in r[0].casefold()]
        with shown:
            for name, count, on, choose in sorted(fits, key=lambda r: not r[2])[:80]:
                with theme.clickable(ui.element("div"), choose).classes("pm-nav on" if on else "pm-nav"):
                    ui.icon("check" if on else "").style("font-size: 17px")
                    ui.label(name).classes("name")
                    ui.label(count).classes("count")

    if len(rows) > 10:
        field = ui.input(placeholder="Find").props("dense").classes("w-full mb-1")
        field.move(target_index=1 if note else 0)
        field.on_value_change(lambda e: draw(e.value or ""))
    draw()
