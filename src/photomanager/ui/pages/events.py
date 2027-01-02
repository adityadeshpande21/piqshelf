"""Functions, festivals, trips and outings."""

from __future__ import annotations

from nicegui import run, ui

from photomanager.domain.events import Event, EventKind
from photomanager.search.filters import FilterSet
from photomanager.services import events as events_svc
from photomanager.services import people as people_svc
from photomanager.ui import media, theme
from photomanager.ui.components.dialogs import ask_text
from photomanager.ui.components.face_picture import face_picture
from photomanager.ui.pages.wall_page import WallPage
from photomanager.ui.shell import Place, Shell

_KINDS = (
    ("", "Everything"),
    (EventKind.FUNCTION, "Functions"),
    (EventKind.FESTIVAL, "Festivals"),
    (EventKind.TRIP, "Trips"),
    (EventKind.OUTING, "Outings"),
)
_AT_ONCE = 60


def events(shell: Shell, place: Place) -> None:
    kind, wanted, shown, hidden = [""], [""], [_AT_ONCE], [False]
    found: list[Event] = []

    with ui.element("div").classes("pm-top"):
        with ui.element("div").classes("pm-bar").style("flex-wrap: nowrap"):
            ui.label("Events").classes("pm-title")
            ui.space()
            field = ui.input(placeholder="Find an event, place or year").classes("w-72").props("clearable")
            field.on_value_change(lambda e: find(e.value or ""))
            with theme.icon_button("more_horiz", tooltip="More"), ui.menu():
                ui.menu_item("Show or hide the ones you hid", lambda: toggle_hidden())
                ui.menu_item("Group my photos again", lambda: again())
        chips = ui.element("div").classes("pm-bar").style("gap: 7px")
    body = ui.element("div").classes("pm-body-area")

    def again() -> None:
        shell.ctx.work.find_events()
        ui.notify("Grouping your photos again. Names you gave stay.")

    async def toggle_hidden() -> None:
        hidden[0] = not hidden[0]
        await load()

    def find(text: str) -> None:
        wanted[0], shown[0] = text.casefold().strip(), _AT_ONCE
        draw()

    def choose(k: str) -> None:
        kind[0], shown[0] = k, _AT_ONCE
        draw()

    async def load() -> None:
        got = await run.io_bound(events_svc.all_events, shell.ctx.settings, hidden[0])
        if got is not None and not body.is_deleted:
            found[:] = got
            draw()

    def draw() -> None:
        counts = {k: sum(not k or e.kind == k for e in found) for k, _ in _KINDS}
        chips.clear()
        with chips:
            for k, label in _KINDS:
                if counts[k] or not k:
                    chip = theme.chip_button(f"{label}  {counts[k]:,}", on_click=lambda _, k=k: choose(k))
                    chip.props(f'aria-pressed={"true" if kind[0] == k else "false"}')
                    if kind[0] == k:
                        chip.classes("on")
        fits = [
            e for e in found
            if (not kind[0] or e.kind == kind[0]) and wanted[0] in f"{e.name} {e.place or ''} {e.days}".casefold()
        ]
        body.clear()
        with body:
            if not fits:
                _nothing(bool(found))
                return
            year = 0
            grid = None
            for e in fits[: shown[0]]:
                if e.first_day.year != year:
                    year = e.first_day.year
                    ui.label(str(year)).classes("pm-heading").style("margin: 14px 0 12px")
                    grid = ui.element("div").classes("pm-cards")
                assert grid is not None
                with grid:
                    _card(shell, e)
            if len(fits) > shown[0]:
                theme.ghost_button(f"Show more ({len(fits) - shown[0]:,} left)", on_click=more).classes("mt-8")

    def more() -> None:
        shown[0] += _AT_ONCE * 2
        draw()

    def _nothing(any_at_all: bool) -> None:
        if any_at_all:
            theme.empty("search_off", "No event fits this", "Try another word, a place or a year.")
        else:
            theme.empty(
                "celebration",
                "Nobody hid any events" if hidden[0] else "No events yet",
                "" if hidden[0] else "Once your photos are scanned, PiqShelf groups them into functions, festivals, trips and outings by date, place and folder.",
            )

    ui.timer(0, load, once=True)
    seen = [shell.ctx.runner.finished]

    async def watch() -> None:
        if seen[0] != shell.ctx.runner.finished:
            seen[0] = shell.ctx.runner.finished
            await load()

    ui.timer(2.0, watch)


def _card(shell: Shell, e: Event) -> None:
    with theme.clickable(ui.element("div"), lambda: shell.go(Place("event", e.id)), e.name).classes("pm-card"):
        with ui.element("div").classes("cover"):
            if e.cover_id:
                ui.element("img").props(f'src="{media.thumb(e.cover_id)}" alt="" loading=lazy')
        with ui.column().classes("gap-0"):
            ui.label(e.name).classes("name")
            ui.label(e.days).classes("pm-caption")
            ui.label(theme.photos(e.photos)).classes("pm-caption")


def event(shell: Shell, place: Place, start: FilterSet | None = None) -> None:
    settings = shell.ctx.settings
    page = events_svc.event_page(place.id, settings)
    if page is None:
        shell.go(Place("events"), remember=False)
        return
    e = page.event

    async def rename() -> None:
        name = await ask_text("What was this?", e.name, "Save", suggestions=())
        if name is not None:
            events_svc.rename(e.id, name, settings)
            shell.again()

    def join(other: Event) -> None:
        events_svc.join(e, other, settings)
        if other.own_title and not e.own_title:
            events_svc.rename(e.id, other.own_title, settings)
        shell.ctx.work.find_events()
        ui.notify(f"{other.name} is now part of this event")
        ui.timer(1.5, shell.again, once=True)

    def hide() -> None:
        events_svc.set_hidden(e.id, not e.hidden, settings)
        ui.notify(f"{e.name} is back" if e.hidden else f"{e.name} is hidden. Its photos stay in your library.")
        shell.back()

    def head() -> None:
        with ui.element("div").classes("pm-head"):
            with ui.element("nav").classes("pm-crumbs"):
                theme.link("Events", on_click=lambda: shell.go(Place("events")))
            with ui.row().classes("w-full items-center gap-2 no-wrap"):
                ui.label(e.name).classes("pm-title pm-wrap")
                theme.icon_button("edit", on_click=rename, tooltip="Change the name", small=True)
                ui.space()
                ui.button("Share", icon="ios_share", on_click=share)
                with theme.icon_button("more_horiz", tooltip="More for this event"), ui.menu():
                    for other, when in ((page.earlier, "before"), (page.later, "after")):
                        if other is not None:
                            ui.menu_item(f"Join with the one {when}: {other.name}", lambda o=other: join(o))
                    ui.menu_item("Show this event again" if e.hidden else "Hide this event", hide)
            with ui.element("div").classes("pm-sub"):
                ui.label(e.days)
                if e.place:
                    ui.label(e.place)
                ui.label(theme.photos(e.photos))

    def share() -> None:
        view = wall.view
        if view is not None:
            shell.pages["share"](shell, shell.ctx.views.ids(view), title=e.name)

    def extra() -> None:
        if not page.people:
            return
        box = ui.element("div").classes("pm-faces").style("padding: 2px 28px 20px")

        async def draw() -> None:
            people = shell.ctx.people_repo()
            covers = {i: p.cover_face_id for i, _, _ in page.people[:14] if (p := people.get(i)) and p.cover_face_id}
            pictures = await run.io_bound(people_svc.face_pictures, list(covers.values()), settings)
            if pictures is None or box.is_deleted:
                return
            with box:
                for person_id, name, n in page.people[:14]:
                    with theme.clickable(
                        ui.element("div"), lambda i=person_id: wall.narrow(FilterSet(event_id=e.id, people=[i])), f"Photos of {name}"
                    ).classes("pm-person"):
                        face_picture(pictures.get(covers.get(person_id, 0)), 56)
                        ui.label(name).classes("pm-label pm-wrap")
                        ui.label(f"{n:,}").classes("pm-caption").style("margin-top: -4px")

        ui.timer(0, draw, once=True)

    wall = WallPage(shell, FilterSet(event_id=e.id), f"Search in {e.name}", head, extra, start=start)
