"""Everyone in the photos, the questions about faces nobody named yet, and one person's page."""

from __future__ import annotations

from pathlib import Path

from nicegui import run, ui

from photomanager.domain.faces import Person
from photomanager.search.filters import FilterSet
from photomanager.services import people as people_svc
from photomanager.ui import theme
from photomanager.ui.components.dialogs import ask_text, confirm
from photomanager.ui.components.face_picture import face_picture
from photomanager.ui.pages.wall_page import Action, WallPage
from photomanager.ui.shell import Place, Shell

_QUESTIONS = 6
Pictures = dict[int, Path]


def people(shell: Shell, place: Place) -> None:
    ctx = shell.ctx
    repo = ctx.people_repo()
    shown, show_hidden = [_QUESTIONS], [False]

    with ui.element("div").classes("pm-top"), ui.element("div").classes("pm-bar"):
        ui.label("People").classes("pm-title")
        ui.space()
        with theme.icon_button("more_horiz", tooltip="More"), ui.menu():
            ui.menu_item("Show or hide the ones you set aside", lambda: toggle_hidden())
    body = ui.element("div").classes("pm-body-area").style("display: flex; flex-direction: column; gap: 34px")

    if not ctx.settings.find_people:
        def start() -> None:
            ctx.work.find_people()
            shell.again()

        with body, theme.empty(
            "groups",
            "Find the people in your photos",
            "PiqShelf groups the faces it finds and asks you who each person is. Everything happens on this Mac. "
            "The first time it downloads two small face models (39 MB).",
        ):
            ui.button("Find people", on_click=start)
        return

    async def draw() -> None:
        page = await run.io_bound(people_svc.people_page, ctx.settings, shown[0], show_hidden[0])
        if page is None or body.is_deleted:
            return
        names = [p.name for p in page.named if p.name]
        body.clear()
        with body:
            if page.groups:
                with ui.column().classes("w-full gap-3"):
                    with ui.column().classes("gap-0"):
                        ui.label("Who is this?").classes("pm-heading")
                        ui.label("Type a name once. If someone shows up twice, use the same name again.").classes("pm-caption")
                    with ui.element("div").classes("pm-ask"):
                        for group in page.groups:
                            question(group, page.faces[group.id], page.pictures, names)
                    if page.waiting > len(page.groups):
                        theme.link(f"Show more ({page.waiting - len(page.groups):,} left)", on_click=more)
            if page.named:
                with ui.column().classes("w-full gap-4"):
                    ui.label(f"{len(page.named):,} {'people' if len(page.named) != 1 else 'person'} you named").classes("pm-heading")
                    with ui.element("div").classes("pm-people"):
                        for person in page.named:
                            card(person, page.pictures, page.new.get(person.id, 0))
            if not page.groups and not page.named:
                busy = ctx.runner.is_running()
                theme.empty(
                    "groups",
                    "Looking for people" if busy else "Nobody is in three or more photos yet",
                    "They show up here once every photo has been looked at." if busy else "",
                )
            if show_hidden[0]:
                with ui.column().classes("w-full gap-4"):
                    ui.label("Set aside").classes("pm-heading")
                    if not page.hidden:
                        ui.label("Nobody is set aside.").classes("pm-caption")
                    with ui.element("div").classes("pm-people"):
                        for person in page.hidden:
                            aside_card(person, page.pictures)

    async def more() -> None:
        shown[0] += _QUESTIONS * 3
        await draw()

    async def toggle_hidden() -> None:
        show_hidden[0] = not show_hidden[0]
        await draw()

    async def answered() -> None:
        await draw()
        await shell.refresh()

    def question(group: Person, faces: list[int], pictures: Pictures, names: list[str]) -> None:
        async def save() -> None:
            name = (field.value or "").strip()
            if not name:
                field.run_method("focus")
            elif people_svc.name_group(faces, name, repo) is None:
                ui.notify("This group has just changed. Please try again.")
                await draw()
            else:
                ui.notify(f"Saved {name}", timeout=1500)
                await answered()

        async def aside() -> None:
            repo.set_hidden(group.id, True)
            await answered()

        with ui.element("div").classes("pm-ask-card"):
            with ui.row().classes("gap-2 no-wrap"):
                for face_id in faces:
                    face_picture(pictures.get(face_id), 58, "10px")
            with ui.row().classes("w-full items-center gap-2 no-wrap"):
                field = ui.input(placeholder="Name", autocomplete=names).classes("flex-1").props('aria-label="Name this person"')
                field.on("keydown.enter", save)
                theme.ghost_button("Save", on_click=save)
            with ui.row().classes("w-full items-center justify-between"):
                ui.label(theme.photos(group.photo_count)).classes("pm-caption")
                theme.link("Not someone I need", on_click=aside)

    def card(person: Person, pictures: Pictures, new: int) -> None:
        with theme.clickable(
            ui.element("div"), lambda: shell.go(Place("person", person.id)), person.name
        ).classes("pm-person"):
            face_picture(pictures.get(person.cover_face_id or 0), 96)
            ui.label(person.name or "").classes("pm-body-strong pm-wrap mt-1")
            ui.label(theme.photos(person.photo_count)).classes("pm-caption")
            if new:
                ui.label(f"{new:,} new to share").classes("pm-badge")

    def aside_card(person: Person, pictures: Pictures) -> None:
        async def back() -> None:
            repo.set_hidden(person.id, False)
            await answered()

        with ui.element("div").classes("pm-person").style("cursor: default"):
            face_picture(pictures.get(person.cover_face_id or 0), 64)
            ui.label(person.name or theme.photos(person.photo_count)).classes("pm-caption")
            theme.link("Bring back", on_click=back)

    seen = [ctx.runner.finished]

    async def watch() -> None:
        """New groups appear as soon as a run ends, but never while a name is being typed."""
        if seen[0] != ctx.runner.finished:
            typing = await ui.run_javascript("document.activeElement?.tagName === 'INPUT' && !!document.activeElement.value")
            if not typing:
                seen[0] = ctx.runner.finished
                await draw()

    ui.timer(0, draw, once=True)
    ui.timer(2.0, watch)


def person(shell: Shell, place: Place, start: FilterSet | None = None) -> None:
    ctx, person_id = shell.ctx, place.id
    repo = ctx.people_repo()
    who = repo.get(person_id)
    if who is None:
        shell.go(Place("people"), remember=False)
        return
    name = who.name or "this person"

    async def rename() -> None:
        new = await ask_text(
            "Change the name", who.name or "", "Save",
            "If someone else already has this name, the two become one person.", [p.name for p in repo.named() if p.name],
        )
        if new:
            shell.go(Place("person", people_svc.rename(person_id, new, repo)), remember=False)

    async def forget() -> None:
        if await confirm(
            f"Remove the name {name}?", "The photos stay where they are. PiqShelf will ask who this is again.", "Remove the name"
        ):
            repo.rename(person_id, None)
            shell.go(Place("people"), remember=False)

    def wrong(ids: list[int]) -> None:
        n = people_svc.not_this_person(ids, person_id, repo)
        ui.notify(f"{theme.photos(n)} removed from {name}")

    def head() -> None:
        away = who.photo_count - repo.count_here(person_id)
        with ui.element("div").classes("pm-head"):
            with ui.element("nav").classes("pm-crumbs"):
                theme.link("People", on_click=lambda: shell.go(Place("people")))
            with ui.row().classes("w-full items-center gap-4 no-wrap"):
                picture = people_svc.face_pictures([who.cover_face_id or 0], ctx.settings)
                face_picture(picture.get(who.cover_face_id or 0), 64)
                with ui.column().classes("gap-0 flex-1").style("min-width: 0"):
                    with ui.row().classes("items-center gap-1 no-wrap"):
                        ui.label(name).classes("pm-title pm-wrap")
                        theme.icon_button("edit", on_click=rename, tooltip="Change the name", small=True)
                    with ui.element("div").classes("pm-sub"):
                        ui.label(theme.photos(who.photo_count))
                        if away > 0:
                            ui.label(f"{away:,} of them on a drive that isn't connected")
                new = ctx.share_repo().new_counts().get(person_id)
                ui.button(
                    f"Share {new:,} new" if new else "Share", icon="ios_share",
                    on_click=lambda: shell.pages["share"](shell, None, person=who),
                )
                with theme.icon_button("more_horiz", tooltip="More"), ui.menu():
                    ui.menu_item("Remove the name", forget)

    def extra() -> None:
        _maybe(shell, person_id, name, lambda: ui.timer(0, page.load, once=True))

    page = WallPage(
        shell, FilterSet(people=[person_id]), f"Search in photos of {name}", head, extra,
        actions=(Action(f"Not {name}", "person_off", wrong),), start=start,
    )


def _maybe(shell: Shell, person_id: int, name: str, on_yes) -> None:  # type: ignore[no-untyped-def]
    """Faces that might be this person too."""
    ctx = shell.ctx
    repo = ctx.people_repo()
    box = ui.column().classes("w-full gap-3").style("padding: 2px 28px 20px")
    box.set_visibility(False)

    def look() -> tuple[list[int], list[tuple[Person, list[int]]], Pictures]:
        own = ctx.people_repo()
        try:
            found = people_svc.suggestions(person_id, own, limit=10)
            groups = [(g, own.sample_faces(g.id)) for g in found.groups]
            ids = [*found.faces, *(f for _, faces in groups for f in faces)]
            return found.faces, groups, people_svc.face_pictures(ids, ctx.settings)
        finally:
            own._conn.close()

    async def draw() -> None:
        found = await run.io_bound(look)
        if found is None or box.is_deleted:
            return
        faces, groups, pictures = found
        box.set_visibility(bool(faces or groups))
        left = [len(faces) + len(groups)]
        with box:
            ui.label(f"Is this {name} too?").classes("pm-heading")
            with ui.element("div").classes("pm-answers"):
                for group, sample in groups:
                    ask(sample[:3], pictures, left, lambda g=group: repo.merge(g.id, into=person_id),
                        lambda g=group: people_svc.refuse_group(g.id, person_id, repo), theme.photos(group.photo_count))
                for face_id in faces:
                    ask([face_id], pictures, left, lambda f=face_id: repo.assign(f, person_id), lambda f=face_id: repo.refuse(f, person_id))

    def ask(faces: list[int], pictures: Pictures, left: list[int], yes, no, note: str = "") -> None:  # type: ignore[no-untyped-def]
        def answer(what, positive: bool) -> None:  # type: ignore[no-untyped-def]
            what()
            item.delete()
            left[0] -= 1
            box.set_visibility(left[0] > 0)
            if positive:
                on_yes()

        with ui.column().classes("gap-2 items-center") as item:
            with ui.row().classes("gap-1 no-wrap"):
                for face_id in faces:
                    face_picture(pictures.get(face_id), 76, "10px")
            if note:
                ui.label(note).classes("pm-caption").style("margin: -4px 0")
            with ui.row().classes("gap-1 no-wrap"):
                theme.small_button("Yes", on_click=lambda: answer(yes, True))
                theme.small_button("No", on_click=lambda: answer(no, False))

    ui.timer(0, draw, once=True)
