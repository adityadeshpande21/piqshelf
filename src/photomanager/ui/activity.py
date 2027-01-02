"""What PiqShelf is doing now, what comes next, and what the last scans found."""

from __future__ import annotations

from collections.abc import Callable
from datetime import date, datetime, timedelta
from typing import TYPE_CHECKING

from nicegui import ui

from photomanager.domain.entities import ScanRun, Source
from photomanager.domain.enums import JobKind, JobState
from photomanager.domain.jobs import JobProgress
from photomanager.services import sources as sources_svc
from photomanager.services.context import AppContext
from photomanager.ui import theme

if TYPE_CHECKING:
    from photomanager.ui.shell import Shell

_DOING = {
    JobKind.SCAN: "Scanning {}",
    JobKind.IMPORT: "Moving the old library in {}",
    JobKind.FACES: "Finding people",
    JobKind.GROUP: "Sorting faces into people",
    JobKind.LOOK: "Looking at what photos show",
    JobKind.TAG: "Adding tags",
    JobKind.EVENTS: "Finding events",
    JobKind.RENDER: "Making a PDF",
}


def is_scanning(ctx: AppContext) -> bool:
    return ctx.runner.status().kind in (JobKind.SCAN, JobKind.IMPORT)


def doing(kind: JobKind, label: str) -> str:
    return _DOING[kind].format(label)


def time_left(seconds: float | None) -> str:
    if not seconds or seconds < 5:
        return ""
    if seconds < 90:
        return "about a minute left"
    if seconds < 5400:
        return f"about {round(seconds / 60)} minutes left"
    return f"about {round(seconds / 3600)} hours left"


def how_far(p: JobProgress) -> str:
    if p.state is JobState.PAUSED:
        return "Paused"
    if p.current_file == "download":
        if p.total:
            return f"Downloading, {p.done / 1e6:,.0f} of {p.total / 1e6:,.0f} MB"
        return "Starting the download"
    if p.total:
        left = time_left(p.eta_seconds)
        return f"{p.done:,} of {p.total:,}" + (f", {left}" if left else "")
    return f"{p.done:,} files checked" if p.kind is JobKind.SCAN and p.done else ""


def when(moment: datetime | date | None) -> str:
    """today at 10:42, yesterday, 3 days ago, or 12 May 2026"""
    if moment is None:
        return "never"
    day = moment.date() if isinstance(moment, datetime) else moment
    ago = (date.today() - day).days
    if ago <= 0:
        return f"today at {moment:%H:%M}" if isinstance(moment, datetime) else "today"
    if ago == 1:
        return "yesterday"
    if timedelta(ago) < timedelta(14):
        return f"{ago} days ago"
    return f"{day.day} {day:%B %Y}"


def outcome(run: ScanRun) -> str:
    if run.state == "stopped":
        return "Stopped before it was done"
    if run.state == "failed":
        return "Couldn't finish"
    parts = []
    if run.added:
        parts.append(f"{run.added:,} new")
    if run.changed:
        parts.append(f"{run.changed:,} changed")
    if run.missing:
        parts.append(f"{run.missing:,} no longer there")
    if run.failed:
        parts.append(f"{run.failed:,} couldn't be read")
    return ", ".join(parts) or "Nothing new"


class Strip:
    """The line at the bottom of the sidebar."""

    def __init__(self, ctx: AppContext, on_open: Callable[[], None]) -> None:
        self._ctx = ctx
        with theme.clickable(ui.element("div"), on_open, "Activity").classes("pm-activity"):
            self._what = ui.label("").classes("what")
            with ui.element("div").classes("pm-meter") as self._meter:
                self._bar = ui.element("div")
            self._more = ui.label("")
        self.refresh()
        ui.timer(1.0, self.refresh)

    def refresh(self) -> None:
        runner, p = self._ctx.runner, self._ctx.runner.status()
        busy = runner.is_running()
        self._meter.set_visibility(busy)
        if busy:
            self._what.set_text(doing(p.kind, p.label))
            waiting = len([w for w in runner.waiting() if w.kind is not JobKind.EVENTS])
            self._more.set_text(how_far(p) or (f"{waiting} more waiting" if waiting else "Just a moment"))
            self._meter.classes(add=None if p.total else "busy", remove="busy" if p.total else None)
            self._bar.style(f"width: {100 * p.done / p.total if p.total else 30:.1f}%")
            return
        if p.state is JobState.ERROR:
            self._what.set_text("Something needs a look")
            self._more.set_text(doing(p.kind, p.label) + " stopped")
            return
        last = next(iter(sources_svc.recent_scans(self._ctx.settings, 1)), None)
        self._what.set_text("Up to date" if last else "Nothing scanned yet")
        self._more.set_text(f"Checked {when(last.finished_at)}" if last else "")


def open_drawer(shell: Shell) -> None:
    ctx = shell.ctx
    with shell.overlay, ui.dialog().props("position=right full-height") as dlg, ui.element("div").classes("pm-drawer"):
        with ui.row().classes("w-full items-center no-wrap"):
            ui.label("Activity").classes("pm-title")
            ui.space()
            theme.icon_button("close", on_click=dlg.close, tooltip="Close")
        now = ui.column().classes("w-full gap-2 mt-4")
        later = ui.column().classes("w-full gap-1 mt-6")
        past = ui.column().classes("w-full gap-0 mt-6")

    drawn: list[object] = [None, None]

    def draw_now() -> None:
        runner, p = ctx.runner, ctx.runner.status()
        busy = runner.is_running()
        now.clear()
        with now:
            if p.state is JobState.ERROR and not busy:
                with ui.element("div").classes("pm-note w-full"):
                    ui.icon("error_outline")
                    ui.label(f"{doing(p.kind, p.label)} stopped: {p.current_file}").classes("pm-wrap")
            if not busy:
                ui.label("Nothing is running.").classes("pm-body")
                theme.ghost_button("Check all folders for new photos", icon="refresh", on_click=check_all)
                return
            ui.label(doing(p.kind, p.label)).classes("pm-body-strong pm-wrap")
            with ui.element("div").classes("pm-meter" + ("" if p.total else " busy")).style("width: 100%"):
                ui.element("div").style(f"width: {100 * p.done / p.total if p.total else 30:.1f}%")
            ui.label(how_far(p)).classes("pm-caption")
            with ui.row().classes("gap-2"):
                if p.state is JobState.PAUSED:
                    theme.small_button("Carry on", icon="play_arrow", on_click=lambda: act(runner.resume))
                else:
                    theme.small_button("Pause", icon="pause", on_click=lambda: act(runner.pause))
                theme.small_button("Stop", icon="stop", on_click=lambda: act(runner.stop))

    def draw_rest() -> None:
        waiting = ctx.runner.waiting()
        state = (tuple(w.key for w in waiting), ctx.runner.finished)
        if state == drawn[0]:
            return
        drawn[0] = state
        later.clear()
        with later:
            if waiting:
                ui.label("Next").classes("pm-eyebrow")
            for w in waiting:
                with ui.row().classes("w-full items-center no-wrap gap-2"):
                    ui.label(doing(w.kind, w.label)).classes("pm-body flex-1 pm-wrap")
                    theme.icon_button(
                        "close", on_click=lambda k=w.key: act(lambda: ctx.runner.stop(k)), tooltip="Take it out", small=True
                    )
        runs = sources_svc.recent_scans(ctx.settings)
        names = {s.id: s for s, _ in shell.sources()}
        past.clear()
        with past:
            if runs:
                ui.label("Last scans").classes("pm-eyebrow mb-1")
            for r in runs:
                _run(shell, r, names.get(r.source_id))

    def act(what: Callable[[], None]) -> None:
        what()
        draw_now()
        draw_rest()
        shell.activity.refresh()

    def check_all() -> None:
        if not ctx.work.check(everything=True):
            ui.notify("None of your photo folders is connected")
        act(lambda: None)

    def tick() -> None:
        if dlg.value:
            draw_now()
            draw_rest()

    draw_now()
    draw_rest()
    with dlg:
        ui.timer(1.0, tick)
    dlg.on("hide", dlg.delete)
    dlg.open()


def _run(shell: Shell, run: ScanRun, source: Source | None) -> None:
    if source is None:
        return
    name = run.rel.rstrip("/").rsplit("/", 1)[-1] or source.label
    with ui.element("div").classes("pm-setting"):
        with ui.column().classes("grow gap-0"):
            ui.label(name).classes("pm-body-strong pm-wrap")
            ui.label(f"{outcome(run)}, {when(run.finished_at)}").classes("pm-caption")
        if run.failed:
            theme.small_button("Show", on_click=lambda: open_problems(source, run.rel, shell.ctx))


def open_problems(source: Source, rel: str, ctx: AppContext) -> None:
    """The files that couldn't be read, and why."""
    found = sources_svc.problems(source, rel, ctx.settings)
    with ui.dialog() as dlg, ui.column().classes("pm-panel gap-3").style("width: 640px"):
        ui.label("Files that couldn't be read").classes("pm-heading")
        ui.label(
            "They are left as they are. PiqShelf tries them again in every scan."
            if found else "Every file can be read now."
        ).classes("pm-caption")
        with ui.column().classes("w-full gap-0").style("max-height: 52vh; overflow-y: auto; flex-wrap: nowrap"):
            for p in found:
                with ui.element("div").classes("pm-setting"), ui.column().classes("grow gap-0"):
                    ui.label(p.path.name).classes("pm-body-strong pm-wrap")
                    ui.label(f"{p.reason}. In {p.path.parent}").classes("pm-caption pm-wrap")
        with ui.row().classes("w-full justify-end"):
            ui.button("Close", on_click=dlg.close)
    dlg.open()
