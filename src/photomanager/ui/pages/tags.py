"""What PiqShelf found in the photos, which tags it looks for, and the ones it isn't sure of."""

from __future__ import annotations

from nicegui import run, ui

from photomanager.domain.entities import Tag
from photomanager.domain.tag_catalog import GROUPS
from photomanager.search.filters import FilterSet
from photomanager.services import tags as tags_svc
from photomanager.ui import media, theme
from photomanager.ui.components.dialogs import ask_text, confirm
from photomanager.ui.components.viewer import open_viewer
from photomanager.ui.pages.wall_page import Action, WallPage
from photomanager.ui.shell import Place, Shell

_ASK = 8
_LEVELS = {"fewer": "Only when sure", "normal": "Normal", "more": "More photos"}


def tags(shell: Shell, place: Place) -> None:
    ctx = shell.ctx
    with ui.element("div").classes("pm-top"), ui.element("div").classes("pm-bar"):
        ui.label("Tags").classes("pm-title")
        ui.space()
        theme.ghost_button("New tag", icon="add", on_click=lambda: new_tag(shell))
        if ctx.settings.find_things:
            theme.ghost_button("Choose tags", icon="checklist", on_click=lambda: choose_tags(shell))
    if not ctx.settings.find_things:
        _offer(shell)
    body = ui.element("div").classes("pm-body-area").style("display: flex; flex-direction: column; gap: 30px")

    async def draw() -> None:
        page = await run.io_bound(tags_svc.tags_page, ctx.settings)
        if page is None or body.is_deleted:
            return
        body.clear()
        with body:
            if not page.groups and ctx.settings.find_things:
                busy = ctx.runner.is_running()
                theme.empty(
                    "sell",
                    "Looking at your photos" if busy else "No tags yet",
                    "Tags show up here as PiqShelf goes along." if busy else "Scan a folder, or tag some photos yourself.",
                )
            for group, cards in page.groups:
                with ui.column().classes("w-full gap-3"):
                    ui.label(group).classes("pm-heading")
                    with ui.element("div").classes("pm-cards"):
                        for card in cards:
                            _card(shell, card)

    seen = [ctx.runner.finished]

    async def watch() -> None:
        if seen[0] != ctx.runner.finished:
            seen[0] = ctx.runner.finished
            await draw()

    ui.timer(0, draw, once=True)
    ui.timer(2.0, watch)


def _offer(shell: Shell) -> None:
    def start() -> None:
        shell.ctx.work.find_things()
        shell.again()

    with theme.empty(
        "sell",
        "Let PiqShelf tag your photos",
        "It looks for festivals, family functions, trips, food and paperwork, and lets you search by describing a photo, in "
        "English or Marathi. Everything happens on this Mac. The first time it downloads a picture model (785 MB).",
    ):
        ui.button("Tag my photos", on_click=start)


def _card(shell: Shell, card: tags_svc.TagCard) -> None:
    with theme.clickable(ui.element("div"), lambda: shell.go(Place("tag", card.tag.id)), card.tag.name).classes("pm-card"):
        with ui.element("div").classes("cover"):
            if card.cover:
                ui.element("img").props(f'src="{media.thumb(card.cover)}" alt="" loading=lazy')
            if card.maybe:
                ui.label(f"{card.maybe:,} to check").classes("pm-badge")
        with ui.column().classes("gap-0"):
            ui.label(card.tag.name).classes("name")
            if card.tag.other_name:
                ui.label(card.tag.other_name).classes("pm-caption")
            ui.label(theme.photos(card.photos) if card.photos else "None added yet").classes("pm-caption")


async def new_tag(shell: Shell) -> None:
    """The name is enough. With a description PiqShelf looks for it too."""
    with ui.dialog() as dlg, ui.column().classes("pm-panel gap-3").style("width: 440px"):
        ui.label("New tag").classes("pm-heading")
        name = ui.input("Name").classes("w-full").props("autofocus")
        looks = ui.input("What do these photos show?").classes("w-full").props('placeholder="our house in Ratnagiri with a red roof"')
        ui.label(
            "Describe it in a few words, in English or Marathi, and PiqShelf finds the photos. "
            "Leave it empty to add the tag to photos yourself."
        ).classes("pm-caption")
        with ui.row().classes("w-full justify-end gap-2 mt-2"):
            theme.ghost_button("Cancel", on_click=lambda: dlg.submit(False))
            ui.button("Add tag", on_click=lambda: dlg.submit(True))
    if not await dlg:
        return
    tag = tags_svc.add_own(name.value or "", looks.value or "", shell.ctx.tag_repo()._conn)
    if tag is None:
        return
    if (looks.value or "").strip():
        if not shell.ctx.settings.find_things:
            shell.ctx.work.find_things()
        shell.ctx.work.tags_changed()
        ui.notify(f"Looking for {tag.name}")
    shell.go(Place("tag", tag.id))


def choose_tags(shell: Shell) -> None:
    """Which tags PiqShelf adds by itself, and how sure it has to be."""
    repo = shell.ctx.tag_repo()
    every = [t for t in repo.every() if t.phrases]
    changed = [False]

    def switch(tag: Tag, on: bool) -> None:
        repo.set_looked_for(tag.id, on)
        changed[0] = True

    def level(tag: Tag, value: str) -> None:
        tags_svc.set_level(tag.id, value, repo._conn)
        changed[0] = True

    def done() -> None:
        dlg.close()
        if changed[0]:
            shell.ctx.work.tags_changed()
            shell.forget_choices()
            shell.again()

    with ui.dialog().props("persistent") as dlg, ui.column().classes("pm-panel gap-3").style("width: 560px"):
        ui.label("Tags PiqShelf adds").classes("pm-heading")
        ui.label("Switching one off takes it away from photos, but never a tag you added yourself.").classes("pm-caption")
        with ui.element("div").style("max-height: 60vh; overflow-y: auto; width: 100%; padding-right: 8px"):
            for group in (tags_svc.OWN, *GROUPS):
                inside = [t for t in every if (t.grouping or tags_svc.OWN) == group]
                if not inside:
                    continue
                ui.label(group).classes("pm-eyebrow mt-4")
                for tag in inside:
                    with ui.element("div").classes("pm-setting").style("padding: 5px 0"):
                        ui.switch(value=tag.looked_for, on_change=lambda e, t=tag: switch(t, e.value)).props(
                            f'dense aria-label="{tag.name}"'
                        )
                        with ui.column().classes("grow gap-0"):
                            ui.label(tag.name)
                            if tag.other_name:
                                ui.label(tag.other_name).classes("pm-caption").style("margin-top: -3px")
                        ui.select(_LEVELS, value=tags_svc.level_of(tag), on_change=lambda e, t=tag: level(t, e.value)).classes("w-40")
        with ui.row().classes("w-full justify-end"):
            ui.button("Done", on_click=done)
    dlg.open()


def tag(shell: Shell, place: Place, start: FilterSet | None = None) -> None:
    repo = shell.ctx.tag_repo()
    found = repo.get(place.id)
    if found is None:
        shell.go(Place("tags"), remember=False)
        return

    async def rename() -> None:
        name = await ask_text("Change the name", found.name, "Save")
        if name and name != found.name:
            other = repo.find(name)
            if other is not None and other.id != found.id:
                ui.notify(f"There already is a tag called {other.name}")
                return
            repo.rename(found.id, name)
            shell.forget_choices()
            shell.again()

    async def delete() -> None:
        if await confirm(f"Delete the tag {found.name}?", "It is taken off every photo. The photos stay.", "Delete tag"):
            repo.delete(found.id)
            shell.forget_choices()
            shell.go(Place("tags"), remember=False)

    def stop() -> None:
        repo.set_looked_for(found.id, False)
        shell.forget_choices()
        ui.notify(f"PiqShelf no longer looks for {found.name}. Tags you added stay.")
        shell.again()

    def wrong(ids: list[int]) -> None:
        for photo_id in ids:
            tags_svc.answer(found.id, photo_id, False, repo)
        ui.notify(f"{theme.photos(len(ids))} no longer tagged {found.name}")

    def head() -> None:
        with ui.element("div").classes("pm-head"):
            with ui.element("nav").classes("pm-crumbs"):
                theme.link("Tags", on_click=lambda: shell.go(Place("tags")))
            with ui.row().classes("w-full items-center gap-2 no-wrap"):
                ui.label(found.name).classes("pm-title pm-wrap")
                if found.other_name:
                    ui.label(found.other_name).classes("pm-title").style("color: var(--pm-text-muted); font-weight: 400")
                ui.space()
                with theme.icon_button("more_horiz", tooltip="More"), ui.menu():
                    if found.looked_for:
                        ui.menu_item("Stop adding this tag", stop)
                    if found.grouping is None:
                        ui.menu_item("Change the name", rename)
                        ui.menu_item("Delete this tag", delete)

    def extra() -> None:
        _check(shell, found, lambda: ui.timer(0, page.load, once=True))

    page = WallPage(
        shell, FilterSet(tags=[found.name]), f"Search in {found.name}", head, extra,
        actions=(Action(f"Not {found.name}", "label_off", wrong),), start=start,
        nothing=lambda: theme.empty("sell", f"No photos tagged {found.name} yet"),
    )


def _check(shell: Shell, tag: Tag, on_yes) -> None:  # type: ignore[no-untyped-def]
    """Photos that come close. A yes or no is never overruled."""
    repo = shell.ctx.tag_repo()
    box = ui.column().classes("w-full gap-3").style("padding: 2px 28px 22px")

    def draw() -> None:
        ids = repo.maybe(tag.id, _ASK)
        total = repo.maybe_counts().get(tag.id, 0)
        box.clear()
        box.set_visibility(bool(ids))
        if not ids:
            return
        view = shell.ctx.views.show_ids(ids)
        left = [len(ids)]
        with box:
            with ui.row().classes("items-baseline gap-3"):
                ui.label(f"Do these fit {tag.name}?").classes("pm-heading")
                if total > len(ids):
                    ui.label(f"{total:,} to check").classes("pm-caption")
            with ui.element("div").classes("pm-answers"):
                for n, photo_id in enumerate(ids):
                    ask(n, photo_id, view, left)

    def ask(n: int, photo_id: int, view, left: list[int]) -> None:  # type: ignore[no-untyped-def]
        def answer(fits: bool) -> None:
            tags_svc.answer(tag.id, photo_id, fits, repo)
            item.delete()
            left[0] -= 1
            if fits:
                on_yes()
            if not left[0]:
                draw()

        with ui.element("div").classes("pm-answer") as item:
            ui.element("img").props(f'src="{media.thumb(photo_id)}" alt=""').on("click", lambda: open_viewer(shell, view, n))
            with ui.element("div").classes("both"):
                theme.small_button("Yes", on_click=lambda: answer(True))
                theme.small_button("No", on_click=lambda: answer(False))

    draw()
