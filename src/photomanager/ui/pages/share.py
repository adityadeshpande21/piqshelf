"""Sending copies of photos to someone. Everything starts out chosen: take away what shouldn't
go, then choose how to send it."""

from __future__ import annotations

from pathlib import Path

from nicegui import run, ui

from photomanager.domain.faces import Person
from photomanager.services import share as share_svc
from photomanager.ui import theme
from photomanager.ui.components.photo_wall import PhotoWall
from photomanager.ui.components.viewer import open_viewer
from photomanager.ui.native_dialogs import pick_folder
from photomanager.ui.shell import Shell

_MANY = 100
_SIZES = {share_svc.PHONE: "Phone size", share_svc.FULL: "Full size"}
_HOW = {
    "copy": "Open the chat in WhatsApp, click where you type, and press ⌘V.",
    "messages": "Finish sending them in Messages.",
    "mail": "Finish sending them in Mail.",
}


def share(shell: Shell, photo_ids: list[int] | None, person: Person | None = None, title: str = "") -> None:
    """Opens over the present page. With a person, only photos they haven't been sent yet are
    offered at first."""
    ctx = shell.ctx
    shares = ctx.share_repo()
    name = person.name if person and person.name else None
    sent_before = shares.last_sent(person.id) if person else None
    only_new = [sent_before is not None]
    size = [share_svc.PHONE]
    ids: list[int] = []
    chosen: set[int] = set()

    shell.overlay.clear()
    shell.page.clear()
    shell.page.run_method("scrollTo", 0, 0)
    with shell.page:
        with ui.element("div").classes("pm-top"):
            with ui.row().classes("w-full items-center gap-3 no-wrap"):
                theme.icon_button("arrow_back", on_click=shell.again, tooltip="Back")
                with ui.column().classes("gap-0 flex-1").style("min-width: 0"):
                    ui.label(f"Share with {name}" if name else f"Share {title}" if title else "Share photos").classes("pm-title pm-wrap")
                    count = ui.label("").classes("pm-caption")
                theme.link("Choose all", on_click=lambda: wall[0].choose_all() if wall else None)
                theme.link("Choose none", on_click=lambda: wall[0].clear_choice() if wall else None)
            with ui.element("div").classes("pm-bar"):
                buttons = [ui.button("Copy for WhatsApp", icon="content_copy", on_click=lambda: send("copy"))]
                for label, icon, action in (
                    ("AirDrop", "wifi_tethering", "airdrop"),
                    ("Messages", "chat_bubble_outline", "messages"),
                    ("Mail", "mail_outline", "mail"),
                ):
                    buttons.append(theme.ghost_button(label, icon=icon, on_click=lambda _, a=action: send(a)))
                buttons.append(theme.ghost_button("Save to a folder", icon="create_new_folder", on_click=lambda: save()))
                ui.space()
                ui.select(_SIZES, value=size[0], on_change=lambda e: size.__setitem__(0, e.value)).classes("w-36").props(
                    'aria-label="Size"'
                )
        with ui.element("div").style("padding: 2px 28px 14px; display: flex; flex-direction: column; gap: 10px"):
            ui.label(
                "Copies are sent, without the place they were taken. Your originals stay as they are."
            ).classes("pm-caption")
            many = ui.element("div").classes("pm-note")
            with many:
                ui.icon("info_outline")
                ui.label("That's a lot for one message. AirDrop or a folder works better.")
            many.set_visibility(False)
            if sent_before is not None:
                with ui.row().classes("items-center gap-2"):
                    chips = {
                        True: theme.chip_button("New for them", on_click=lambda: show(True)),
                        False: theme.chip_button("Every photo", on_click=lambda: show(False)),
                    }
                    ui.label(f"Last shared on {sent_before.day} {sent_before:%B %Y}").classes("pm-caption")
        area = ui.element("div").classes("pm-body-area")
    wall: list[PhotoWall] = []

    def show(new: bool) -> None:
        only_new[0] = new
        load()

    def load() -> None:
        ids[:] = shares.photo_ids(person.id, only_new[0]) if person else list(photo_ids or [])
        chosen.clear()
        if sent_before is not None:
            for new, chip in chips.items():
                chip.classes(add="on" if only_new[0] is new else None, remove=None if only_new[0] is new else "on")
        wall.clear()
        area.clear()
        with area:
            if ids:
                view = ctx.views.show_ids(ids)
                wall.append(
                    PhotoWall(
                        view, 150, lambda index, _: open_viewer(shell, view, index), pick, everything_chosen=True
                    )
                )
            else:
                theme.empty(
                    "done_all", f"{name} already has every photo" if name and only_new[0] else "No photos to share"
                )
        update()

    def pick(picked: list[int]) -> None:
        chosen.clear()
        chosen.update(picked)
        update()

    def update() -> None:
        count.set_text(f"{len(chosen):,} of {theme.photos(len(ids))} chosen" if ids else "")
        many.set_visibility(len(chosen) > _MANY)
        for button in buttons:
            button.set_enabled(bool(chosen))

    async def save() -> None:
        folder = await pick_folder()
        if folder is not None:
            await send("folder", share_svc.folder_for(folder, name or title or "Shared photos"))

    async def send(action: str, folder: Path | None = None) -> None:
        picked = shares.photos([i for i in ids if i in chosen])
        progress = [0, len(picked)]
        with ui.dialog().props("persistent") as dlg, ui.column().classes("pm-panel gap-4").style("width: 420px") as panel:
            step = ui.label("Getting the photos ready…").classes("pm-heading")
            bar = ui.linear_progress(value=0, show_value=False).props("color=primary")
            ui.timer(0.2, lambda: bar.set_value(progress[0] / max(1, progress[1])))
        dlg.open()

        def finish(heading: str, text: str) -> None:
            panel.clear()
            with panel:
                ui.label(heading).classes("pm-heading")
                ui.label(text).classes("pm-body").style("overflow-wrap: anywhere")

        target = folder or share_svc.outbox(ctx.settings, name or title or "Photos")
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
            step.set_text("Waiting for you to finish sending…" if action != "copy" else "Copying…")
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

        missed = f" {theme.photos(prepared.failed)} couldn't be read and were left out." if prepared.failed else ""

        def done(mark: bool) -> None:
            dlg.close()
            if mark and person is not None:
                share_svc.mark_sent(person.id, prepared.photo_ids, shares)
                ui.notify(f"Next time you'll only see new photos for {name or 'this person'}", color="positive")
                shell.again()

        if action == "airdrop" and person is not None:
            done(True)
            return
        if action == "folder":
            finish(f"{theme.photos(len(prepared.files))} saved", f"They are in {prepared.folder}.{missed}")
        else:
            verb = "copied" if action == "copy" else "ready"
            finish(f"{theme.photos(len(prepared.files))} {verb}", _HOW.get(action, "") + missed)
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
