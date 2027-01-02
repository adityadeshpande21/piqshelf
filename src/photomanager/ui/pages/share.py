from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from nicegui import run, ui

from photomanager.domain.faces import Person
from photomanager.services import share as share_svc
from photomanager.services.context import AppContext
from photomanager.ui import theme
from photomanager.ui.native_dialogs import pick_folder

_AT_ONCE = 120
_MANY = 100
_SIZES = {share_svc.PHONE: "Phone size", share_svc.FULL: "Full size"}
_HOW = {
    "copy": "Open the chat in WhatsApp, click where you type, and press ⌘V.",
    "messages": "Finish sending them in Messages.",
    "mail": "Finish sending them in Mail.",
}


def _photos(n: int) -> str:
    return f"{n:,} photo{'s' if n != 1 else ''}"


def render_share(
    ctx: AppContext,
    on_back: Callable[[], None],
    person: Person | None = None,
    photo_ids: list[int] | None = None,
) -> None:
    """Everything starts out selected: take away what shouldn't go, then choose how to send it.
    With a person, only photos they haven't been sent yet are offered at first."""
    shares = ctx.share_repo()
    name = person.name if person and person.name else None
    sent_before = shares.last_sent(person.id) if person else None
    only_new = [sent_before is not None]
    size = [share_svc.PHONE]
    ids: list[int] = []
    chosen: set[int] = set()
    tiles: dict[int, ui.element] = {}
    shown = [0]

    with ui.column().classes("w-full min-h-screen gap-0").style("background: var(--pm-bg)"):
        with ui.column().classes("pm-sticky w-full gap-3 px-6 py-3"):
            with ui.row().classes("w-full items-center gap-3"):
                theme.icon_button("arrow_back", on_click=on_back, tooltip="Back")
                ui.label(f"Share with {name}" if name else "Share photos").classes("pm-title")
                count = ui.label("").classes("pm-caption")
                ui.space()
                ui.button("All", on_click=lambda: choose_all(True)).classes(remove="pm-btn", add="pm-btn-sm")
                ui.button("None", on_click=lambda: choose_all(False)).classes(remove="pm-btn", add="pm-btn-sm")
            with ui.row().classes("w-full items-center gap-2"):
                buttons = [ui.button("Copy for WhatsApp", icon="content_copy", on_click=lambda: send("copy"))]
                for label, icon, action in (
                    ("AirDrop", "wifi_tethering", "airdrop"),
                    ("Messages", "chat_bubble_outline", "messages"),
                    ("Mail", "mail_outline", "mail"),
                ):
                    buttons.append(theme.ghost_button(label, icon=icon, on_click=lambda _, a=action: send(a)))
                buttons.append(theme.ghost_button("Save to a folder", icon="folder_open", on_click=lambda: save()))
                ui.space()
                ui.select(_SIZES, value=size[0], on_change=lambda e: size.__setitem__(0, e.value)).classes(
                    "w-36"
                ).props('aria-label="Size"')
            ui.label(
                "Copies are sent, without the place they were taken. Your originals stay as they are."
            ).classes("pm-caption")
            many = ui.label("That's a lot for one message. AirDrop or a folder works better.").classes(
                "pm-warn-row"
            )
        if sent_before is not None:
            with ui.row().classes("w-full items-center gap-2 px-6 pt-4"):
                new_chip = ui.button("New for them", on_click=lambda: show(True)).classes(
                    remove="pm-btn", add="pm-chip"
                )
                all_chip = ui.button("Every photo", on_click=lambda: show(False)).classes(
                    remove="pm-btn", add="pm-chip"
                )
                ui.label(f"Last shared on {sent_before:%d %B %Y}").classes("pm-caption")
        empty = ui.column().classes("items-center py-16 gap-3 w-full")
        grid = ui.element("div").classes("grid w-full px-6 py-4").style(
            "gap: 7px; grid-template-columns: repeat(auto-fill, minmax(150px, 1fr))"
        )
        more = theme.ghost_button("Show more", on_click=lambda: draw_more()).classes("mx-auto my-4")

    def show(new: bool) -> None:
        only_new[0] = new
        load()

    def load() -> None:
        ids[:] = shares.photo_ids(person.id, only_new[0]) if person else list(photo_ids or [])
        chosen.clear()
        chosen.update(ids)
        tiles.clear()
        grid.clear()
        shown[0] = 0
        if sent_before is not None:
            new_chip.classes(add="on" if only_new[0] else None, remove=None if only_new[0] else "on")
            all_chip.classes(add=None if only_new[0] else "on", remove="on" if only_new[0] else None)
        empty.clear()
        empty.set_visibility(not ids)
        if not ids:
            with empty:
                ui.icon("done_all", size="xl").style("color: var(--pm-text-muted)")
                ui.label(
                    f"{name} already has every photo" if name and only_new[0] else "No photos to share"
                ).classes("pm-body")
        draw_more()
        update()

    def draw_more() -> None:
        batch = ids[shown[0] : shown[0] + _AT_ONCE]
        shown[0] += len(batch)
        with grid:
            for photo in shares.photos(batch):
                tile = ui.element("div").classes("pm-tile pm-choice cursor-pointer overflow-hidden")
                tile.props(f'role="checkbox" tabindex="0" aria-label="{photo.filename.replace(chr(34), "")}"')
                tile.on("click", lambda _, i=photo.id: toggle(i)).on(
                    "keydown.space.prevent", lambda _, i=photo.id: toggle(i)
                )
                with tile:
                    if photo.thumb_path:
                        ui.image(photo.thumb_path).props("no-spinner no-transition").classes("w-full h-full")
                tiles[photo.id] = tile
                paint(photo.id)
        more.set_visibility(shown[0] < len(ids))

    def paint(photo_id: int) -> None:
        tile = tiles.get(photo_id)
        if tile is not None:
            on = photo_id in chosen
            tile.classes(add="selected" if on else None, remove=None if on else "selected")
            tile.props(f"aria-checked={'true' if on else 'false'}")

    def toggle(photo_id: int) -> None:
        chosen.symmetric_difference_update({photo_id})
        paint(photo_id)
        update()

    def choose_all(on: bool) -> None:
        chosen.clear()
        if on:
            chosen.update(ids)
        for photo_id in tiles:
            paint(photo_id)
        update()

    def update() -> None:
        count.set_text(f"{len(chosen):,} of {_photos(len(ids))} selected" if ids else "")
        many.set_visibility(len(chosen) > _MANY)
        for button in buttons:
            button.set_enabled(bool(chosen))

    async def save() -> None:
        folder = await pick_folder()
        if folder is not None:
            await send("folder", share_svc.folder_for(folder, name or "Shared photos"))

    async def send(action: str, folder: Path | None = None) -> None:
        picked = shares.photos([i for i in ids if i in chosen])
        progress = [0, len(picked)]
        with ui.dialog().props("persistent") as dlg, ui.column().classes("pm-panel w-96 gap-4") as panel:
            title = ui.label("Getting the photos ready…").classes("pm-heading")
            bar = ui.linear_progress(value=0, show_value=False).props("color=primary")
            ui.timer(0.2, lambda: bar.set_value(progress[0] / max(1, progress[1])))
        dlg.open()

        def finish(heading: str, text: str) -> None:
            panel.clear()
            with panel:
                ui.label(heading).classes("pm-heading")
                ui.label(text).classes("pm-body").style("overflow-wrap: anywhere")

        target = folder or share_svc.outbox(ctx.settings, name or "Photos")
        prepared = await run.io_bound(
            share_svc.prepare, picked, target, size[0], lambda done, _total: progress.__setitem__(0, done)
        )
        if prepared is None:  # the app is closing
            return
        if not prepared.files:
            finish(
                "The photos couldn't be read",
                "Check that your photo drive is connected, then try again.",
            )
            with panel, ui.row().classes("justify-end w-full"):
                ui.button("Close", on_click=dlg.close)
            return

        sent = True
        if action != "folder":
            title.set_text("Waiting for you to finish sending…" if action != "copy" else "Copying…")
            bar.set_visibility(False)
            try:
                sent = bool(await run.io_bound(share_svc.hand_over, action, prepared))
            except share_svc.MacShareError as exc:
                finish("This didn't work", str(exc))
                with panel, ui.row().classes("justify-end gap-2 w-full"):
                    theme.ghost_button("Show the files", on_click=lambda: share_svc.show_folder(prepared.folder))
                    ui.button("Close", on_click=dlg.close)
                return
        if not sent:
            dlg.close()
            return

        missed = f" {_photos(prepared.failed)} couldn't be read and were left out." if prepared.failed else ""

        def done(mark: bool) -> None:
            dlg.close()
            if mark and person is not None:
                share_svc.mark_sent(person.id, prepared.photo_ids, shares)
                ui.notify(f"Next time you'll only see new photos for {name or 'this person'}", color="positive")
                on_back()

        if action == "airdrop" and person is not None:
            done(True)
            return
        if action == "folder":
            finish(f"{_photos(len(prepared.files))} saved", f"They are in {prepared.folder}.{missed}")
        else:
            verb = "copied" if action == "copy" else "ready"
            finish(f"{_photos(len(prepared.files))} {verb}", _HOW.get(action, "") + missed)
        with panel:
            if person is not None:
                ui.label(f"PiqShelf can remember that {name or 'this person'} has these.").classes("pm-caption")
            with ui.row().classes("justify-end gap-2 w-full"):
                theme.ghost_button("Show the files", on_click=lambda: share_svc.show_folder(prepared.folder))
                if person is not None:
                    theme.ghost_button("Not sent", on_click=lambda: done(False))
                    ui.button("They're sent", on_click=lambda: done(True))
                else:
                    ui.button("Done", on_click=lambda: done(False))

    load()
