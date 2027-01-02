from __future__ import annotations

from nicegui import ui

from photomanager.domain.enums import JobKind, JobState
from photomanager.domain.jobs import JobProgress
from photomanager.services import lifecycle as svc
from photomanager.system.job_runner import JobRunner


def _time_left(seconds: float | None) -> str:
    if not seconds or seconds < 1:
        return ""
    if seconds < 90:
        return f", about {round(seconds)} seconds left"
    if seconds < 5400:
        return f", about {round(seconds / 60)} minutes left"
    return f", about {round(seconds / 3600)} hours left"


class ProgressBanner:
    def __init__(self, runner: JobRunner) -> None:
        self._runner = runner
        self._container = ui.row().classes("pm-banner w-full items-center gap-4 px-4 py-2")
        self._build()

    def _build(self) -> None:
        with self._container:
            self._icon = ui.icon("sync", size="sm").style("color: var(--pm-accent)")
            self._label = ui.label("").classes("flex-1 pm-body")
            self._progress_bar = ui.linear_progress(value=0).classes("w-32")
            self._pause_btn = ui.button("Pause", on_click=self._toggle_pause).classes(
                remove="pm-btn", add="pm-btn-sm"
            )

        ui.timer(2.0, self._refresh)
        self._refresh()

    def refresh(self) -> None:
        self._refresh()

    def _refresh(self) -> None:
        progress = svc.job_status(self._runner)

        if progress.state == JobState.DONE:
            self._container.set_visibility(False)
            return

        self._container.set_visibility(True)
        self._pause_btn.set_visibility(progress.state != JobState.ERROR)

        if progress.state == JobState.ERROR:
            self._icon.name = "error_outline"
            self._progress_bar.set_value(0)
            self._label.set_text(f"Stopped: {progress.current_file}")
            return

        if progress.kind == JobKind.IMPORT:
            self._progress_bar.set_value(0)
            self._label.set_text(f"Moving the old library in {progress.current_file} to this Mac…")
        elif progress.kind in (JobKind.FACES, JobKind.GROUP):
            self._show_people(progress)
        elif progress.total and progress.total > 0:
            ratio = progress.done / progress.total
            self._progress_bar.set_value(ratio)
            eta = _time_left(progress.eta_seconds)
            if progress.kind == JobKind.EMBED:
                verb = "Preparing semantic search"
            elif progress.kind == JobKind.RENDER:
                verb = "Rendering"
            else:
                verb = "Indexing"
            self._label.set_text(f"{verb}: {progress.done} / {progress.total}{eta}")
        else:
            self._progress_bar.set_value(0)
            verb = "Embedding" if progress.kind == JobKind.EMBED else "Scanning"
            self._label.set_text(f"{verb}… {progress.done} files found")

        if progress.state == JobState.PAUSED:
            self._pause_btn.set_text("Resume")
            self._icon.name = "pause"
        else:
            self._pause_btn.set_text("Pause")
            self._icon.name = "psychology" if progress.kind == JobKind.EMBED else "sync"

    def _show_people(self, progress: JobProgress) -> None:
        done, total = progress.done, progress.total or 0
        self._progress_bar.set_value(done / total if total else 0)
        if progress.current_file == "download":
            self._label.set_text(f"Downloading the face models: {done / 1e6:.0f} of {total / 1e6:.0f} MB")
        elif progress.kind == JobKind.GROUP:
            self._label.set_text("Sorting faces into people…")
        else:
            eta = _time_left(progress.eta_seconds)
            self._label.set_text(f"Looking for people: {done:,} of {total:,} photos{eta}")

    def _toggle_pause(self) -> None:
        progress = svc.job_status(self._runner)
        if progress.state == JobState.PAUSED:
            svc.resume_indexing(self._runner)
        else:
            svc.pause_indexing(self._runner)
        self._refresh()
