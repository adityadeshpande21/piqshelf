from __future__ import annotations

from nicegui import ui

from photomanager.domain.enums import JobKind, JobState
from photomanager.services import lifecycle as svc
from photomanager.system.job_runner import JobRunner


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

    def _refresh(self) -> None:
        progress = svc.job_status(self._runner)

        if progress.state == JobState.DONE:
            self._container.set_visibility(False)
            return

        self._container.set_visibility(True)

        if progress.total and progress.total > 0:
            ratio = progress.done / progress.total
            self._progress_bar.set_value(ratio)
            eta = f" (~{int(progress.eta_seconds)}s remaining)" if progress.eta_seconds else ""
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

    def _toggle_pause(self) -> None:
        progress = svc.job_status(self._runner)
        if progress.state == JobState.PAUSED:
            svc.resume_indexing(self._runner)
        else:
            svc.pause_indexing(self._runner)
        self._refresh()
