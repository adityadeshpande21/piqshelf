from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from nicegui import run, ui

from photomanager.domain.faces import Person
from photomanager.services import people as people_svc
from photomanager.services.context import AppContext
from photomanager.ui import theme
from photomanager.ui.components.confirm_dialog import open_confirm_dialog
from photomanager.ui.components.face_picture import face_picture
from photomanager.ui.components.progress_banner import ProgressBanner

_GROUPS_AT_ONCE = 8
Pictures = dict[int, Path]


def _photos(n: int) -> str:
    return f"{n:,} photo{'s' if n != 1 else ''}"


def render_people(ctx: AppContext, on_open: Callable[[int], None]) -> None:
    people = ctx.people_repo()
    shown = [_GROUPS_AT_ONCE]
    show_hidden = [False]

    def start() -> None:
        if not people_svc.find_people(ctx.settings, ctx.face_finder, ctx.runner):
            ui.notify("PiqShelf is still busy. It will look for people right after that.")
        banner.refresh()
        ui.timer(0, draw, once=True)

    with ui.column().classes("w-full min-h-screen gap-0").style("background: var(--pm-bg)"):
        with ui.row().classes("w-full items-center px-6 py-3 gap-4").style(
            "border-bottom: 1px solid var(--pm-border)"
        ):
            ui.label("People").classes("pm-title")
        banner = ProgressBanner(ctx.runner)
        body = ui.column().classes("w-full p-6 gap-8")

    async def draw() -> None:
        page = await run.io_bound(people_svc.people_page, ctx.settings, shown[0], show_hidden[0])
        if page is None:  # the app is closing
            return
        named, groups, hidden = page.named, page.groups, page.hidden
        new, waiting, faces, pictures = page.new, page.waiting, page.faces, page.pictures
        names = [p.name for p in named if p.name]

        body.clear()
        with body:
            if not ctx.settings.find_people:
                _intro(start)
                return
            if named:
                with ui.column().classes("w-full gap-4"):
                    ui.label("People you named").classes("pm-heading")
                    with ui.element("div").classes("pm-people-grid"):
                        for person in named:
                            _card(person, pictures, new.get(person.id, 0))
            if groups:
                with ui.column().classes("w-full gap-4"):
                    with ui.column().classes("gap-1"):
                        ui.label("Who is this?").classes("pm-heading")
                        ui.label(
                            "Type a name once. Use the same name again if one person shows up twice."
                        ).classes("pm-caption")
                    with ui.element("div").classes("pm-people-grid wide"):
                        for group in groups:
                            _question(group, faces[group.id], pictures, names)
                    if waiting > len(groups):
                        theme.ghost_button(f"Show more ({waiting - len(groups):,} left)", on_click=more)
            if not groups and not named:
                _empty()
            with ui.row().classes("items-center gap-3"):
                ui.button(
                    "Hide the ones you set aside" if show_hidden[0] else "Show the ones you set aside",
                    on_click=toggle_hidden,
                ).classes(remove="pm-btn", add="pm-btn-sm")
            if show_hidden[0]:
                if not hidden:
                    ui.label("Nobody is set aside.").classes("pm-caption")
                with ui.element("div").classes("pm-people-grid"):
                    for person in hidden:
                        _hidden_card(person, pictures)

    async def more() -> None:
        shown[0] += _GROUPS_AT_ONCE * 2
        await draw()

    async def toggle_hidden() -> None:
        show_hidden[0] = not show_hidden[0]
        await draw()

    def _question(group: Person, faces: list[int], pictures: Pictures, names: list[str]) -> None:
        async def save() -> None:
            name = (field.value or "").strip()
            if not name:
                field.run_method("focus")
                return
            if people_svc.name_group(faces, name, people) is None:
                ui.notify("This group has just changed. Please try again.")
            else:
                ui.notify(f"Saved {name}", color="positive", timeout=1500)
            await draw()

        async def aside() -> None:
            people.set_hidden(group.id, True)
            await draw()

        with ui.column().classes("pm-card p-4 gap-3").style("min-width: 0"):
            with ui.row().classes("gap-2 no-wrap"):
                for face_id in faces:
                    face_picture(pictures.get(face_id), 60, "12px")
            ui.label(_photos(group.photo_count)).classes("pm-caption")
            with ui.row().classes("w-full items-center gap-2 no-wrap"):
                field = ui.input(placeholder="Name", autocomplete=names).classes("flex-1").props(
                    'aria-label="Name this person"'
                )
                field.on("keydown.enter", save)
                ui.button("Save", on_click=save)
            ui.button("Not someone I need", on_click=aside).classes(remove="pm-btn", add="pm-btn-sm")

    def _card(person: Person, pictures: Pictures, new: int) -> None:
        with ui.column().classes("pm-card cursor-pointer items-center p-4 gap-2").on(
            "click", lambda: on_open(person.id)
        ).props('role="button" tabindex="0"').on("keydown.enter", lambda: on_open(person.id)):
            face_picture(pictures.get(person.cover_face_id or 0), 92)
            ui.label(person.name or "").classes("pm-body-strong text-center").style(
                "overflow-wrap: anywhere"
            )
            ui.label(_photos(person.photo_count)).classes("pm-caption")
            if new:
                ui.label(f"{new:,} new to share").classes("pm-badge-new")

    def _hidden_card(person: Person, pictures: Pictures) -> None:
        async def back() -> None:
            people.set_hidden(person.id, False)
            await draw()

        with ui.column().classes("pm-card items-center p-4 gap-2"):
            face_picture(pictures.get(person.cover_face_id or 0), 64)
            ui.label(person.name or _photos(person.photo_count)).classes("pm-caption")
            ui.button("Bring back", on_click=back).classes(remove="pm-btn", add="pm-btn-sm")

    def _empty() -> None:
        busy = ctx.runner.is_running()
        with ui.column().classes("items-center py-16 gap-3 w-full"):
            ui.icon("groups", size="xl").style("color: var(--pm-text-muted)")
            ui.label(
                "Looking for people…" if busy else "Nobody appears in three or more photos yet"
            ).classes("pm-body")
            if busy:
                ui.label("They appear here once every photo has been looked at.").classes("pm-caption")

    was_running = [ctx.runner.is_running()]

    async def watch() -> None:
        """Shows the new groups as soon as a run finishes, but never while the user is typing."""
        running = ctx.runner.is_running()
        if was_running[0] and not running:
            await draw()
        was_running[0] = running

    ui.timer(0, draw, once=True)
    ui.timer(1.5, watch)


def _intro(start: Callable[[], None]) -> None:
    with ui.column().classes("items-center py-16 gap-4 w-full"):
        ui.icon("groups", size="xl").style("color: var(--pm-accent)")
        ui.label("Find the people in your photos").classes("pm-display")
        ui.label(
            "PiqShelf groups the faces it finds and asks who each person is. Everything happens on "
            "this Mac. The first time, it downloads two small face models (39 MB)."
        ).classes("pm-body text-center max-w-md").style("color: var(--pm-text-secondary)")
        ui.button("Find people", icon="search", on_click=start).props("size=lg")


def render_person(
    person_id: int,
    ctx: AppContext,
    on_back: Callable[[], None],
    on_open: Callable[[int], None],
    on_share: Callable[[Person], None],
) -> None:
    """One person: their photos, plus the faces that might also be them."""
    from photomanager.search.filters import FilterSet, Page
    from photomanager.ui.components.photo_grid import PhotoGrid

    repo = ctx.write_repo()
    people = ctx.people_repo(repo)
    person = people.get(person_id)
    if person is None:
        on_back()
        return
    name = person.name or "this person"
    grid_ref: list[PhotoGrid] = []

    def rename_dialog() -> None:
        with ui.dialog() as dlg, ui.column().classes("pm-panel w-96 gap-4"):
            ui.label("Change the name").classes("pm-heading")
            field = ui.input(value=person.name or "", autocomplete=[p.name for p in people.named() if p.name])
            field.classes("w-full").props("autofocus")
            ui.label("If another person already has this name, the two become one.").classes("pm-caption")

            def save() -> None:
                if (field.value or "").strip():
                    new_id = people_svc.rename(person_id, field.value, people)
                    dlg.close()
                    on_open(new_id)

            field.on("keydown.enter", save)
            with ui.row().classes("justify-end gap-2 w-full"):
                theme.ghost_button("Cancel", on_click=dlg.close)
                ui.button("Save", on_click=save)
        dlg.open()

    def forget() -> None:
        def yes() -> None:
            people.rename(person_id, None)
            on_back()

        open_confirm_dialog(
            title=f"Remove the name {name}?",
            body="The photos stay where they are. PiqShelf will ask who this is again.",
            confirm_label="Remove name",
            on_confirm=yes,
        )

    with ui.column().classes("w-full min-h-screen gap-0").style("background: var(--pm-bg)"):
        toolbar = ui.row().classes("pm-sticky w-full items-center px-6 py-3 gap-3").style(
            "min-height: 62px"
        )
        ProgressBanner(ctx.runner)
        maybe = ui.column().classes("w-full px-6 pt-5 gap-3")
        maybe.set_visibility(False)

        def fetch(filters: FilterSet, page: Page):  # type: ignore[no-untyped-def]
            return people_svc.person_photos(person_id, page, people)

        def open_photo(photo_id: int) -> None:
            from photomanager.ui.pages.detail import render_detail

            ids = [p.id for p in people.photos_of(person_id, Page(limit=1000))]
            render_detail(photo_id, ctx, ids, on_close=refresh)

        def draw_toolbar(selected: set[int]) -> None:
            toolbar.clear()
            with toolbar:
                if selected:
                    ui.label(f"{len(selected)} selected").classes("pm-body-strong")
                    theme.ghost_button(f"Not {name}", on_click=lambda: wrong(list(selected)))
                    ui.space()
                    theme.ghost_button("Clear", icon="close", on_click=lambda: grid_ref[0].clear_selection())
                    return
                theme.icon_button("arrow_back", on_click=on_back, tooltip="All people")
                ui.label(name).classes("pm-title")
                theme.icon_button("edit", on_click=rename_dialog, tooltip="Change the name")
                theme.icon_button("person_off", on_click=forget, tooltip="Remove the name")
                ui.space()
                theme.ghost_button("Select", on_click=lambda: grid_ref[0].enter_select_mode())
                new = ctx.share_repo(repo).new_counts().get(person_id)
                ui.button(
                    "Share" if new is None else f"Share {new:,} new" if new else "Share again",
                    icon="ios_share",
                    on_click=lambda: on_share(person),
                )

        def refresh() -> None:
            grid_ref[0].refresh()
            ui.timer(0, draw_maybe, once=True)

        def wrong(photo_ids: list[int]) -> None:
            n = people_svc.not_this_person(photo_ids, person_id, people)
            ui.notify(f"{_photos(n)} removed from {name}")
            refresh()

        away = person.photo_count - people.count_here(person_id)
        if away > 0:
            with ui.row().classes("pm-warn-row mx-6 mt-4"):
                ui.icon("link_off", size="xs")
                ui.label(
                    f"{away:,} more photo{'s' if away != 1 else ''} of {name} on a drive that isn't connected"
                )
        draw_toolbar(set())
        grid_ref.append(PhotoGrid(fetch, open_photo, on_selection_change=draw_toolbar))

    async def draw_maybe() -> None:
        def look():  # type: ignore[no-untyped-def]
            own = ctx.people_repo()
            try:
                found = people_svc.suggestions(person_id, own, limit=12)
                groups = [(g, own.sample_faces(g.id)) for g in found.groups]
                ids = [*found.faces, *(f for _, faces in groups for f in faces)]
                return found.faces, groups, people_svc.face_pictures(ids, ctx.settings)
            finally:
                own._conn.close()

        found = await run.io_bound(look)
        if found is None:  # the app is closing
            return
        faces, groups, pictures = found
        maybe.clear()
        maybe.set_visibility(bool(faces or groups))
        with maybe:
            ui.label(f"Is this {name} too?").classes("pm-heading")
            with ui.row().classes("gap-3 items-stretch"):
                for group, sample in groups:
                    _group_answer(group, sample, pictures)
                for face_id in faces:
                    _face_answer(face_id, pictures)

    def _answers(yes: Callable[[], None], no: Callable[[], None]) -> None:
        with ui.row().classes("gap-1 no-wrap"):
            ui.button("Yes", on_click=yes).classes(remove="pm-btn", add="pm-btn-sm")
            ui.button("No", on_click=no).classes(remove="pm-btn", add="pm-btn-sm")

    def _face_answer(face_id: int, pictures: Pictures) -> None:
        def answer(yes: bool) -> None:
            if yes:
                people.assign(face_id, person_id)
                grid_ref[0].refresh()
            else:
                people.refuse(face_id, person_id)
            box.delete()

        with ui.column().classes("items-center gap-2") as box:
            face_picture(pictures.get(face_id), 84, "14px")
            _answers(lambda: answer(True), lambda: answer(False))

    def _group_answer(group: Person, sample: list[int], pictures: Pictures) -> None:
        def answer(yes: bool) -> None:
            if yes:
                people.merge(group.id, into=person_id)
                grid_ref[0].refresh()
            else:
                people_svc.refuse_group(group.id, person_id, people)
            box.delete()

        with ui.column().classes("items-center gap-2") as box:
            with ui.row().classes("gap-1 no-wrap"):
                for face_id in sample[:3]:
                    face_picture(pictures.get(face_id), 84, "14px")
            with ui.row().classes("items-center gap-2 no-wrap"):
                ui.label(_photos(group.photo_count)).classes("pm-caption")
                _answers(lambda: answer(True), lambda: answer(False))

    ui.timer(0, draw_maybe, once=True)

