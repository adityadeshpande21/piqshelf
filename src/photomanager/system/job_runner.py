from __future__ import annotations

import copy
import threading
from collections.abc import Callable

from photomanager.domain.enums import JobKind, JobState
from photomanager.domain.jobs import JobProgress


class JobRunner:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._pause_event = threading.Event()
        self._pause_event.set()  # not paused initially
        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None
        self._progress: JobProgress = JobProgress(
            kind=JobKind.SCAN, state=JobState.DONE
        )

    def status(self) -> JobProgress:
        # Defensive copy taken at read time -- self._progress is the SAME object
        # the running job mutates in place, so this snapshot reflects live state.
        with self._lock:
            return copy.copy(self._progress)

    @property
    def pause_event(self) -> threading.Event:
        return self._pause_event

    def is_running(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def submit(self, job: Callable[[JobProgress, threading.Event], None], kind: JobKind) -> None:
        if self.is_running():
            return

        progress = JobProgress(kind=kind, state=JobState.QUEUED)
        with self._lock:
            self._progress = progress
        self._stop_event.clear()
        self._pause_event.set()

        def _worker() -> None:
            progress.state = JobState.RUNNING
            try:
                job(progress, self._pause_event)
                progress.state = JobState.DONE
            except Exception as exc:
                progress.state = JobState.ERROR
                progress.error_count += 1
                progress.current_file = str(exc)

        self._thread = threading.Thread(target=_worker, daemon=True, name=f"job-{kind.value}")
        self._thread.start()

    def pause(self) -> None:
        self._pause_event.clear()
        with self._lock:
            self._progress.state = JobState.PAUSED

    def resume(self) -> None:
        self._pause_event.set()
        with self._lock:
            if self._progress.state == JobState.PAUSED:
                self._progress.state = JobState.RUNNING

    def cancel(self) -> None:
        self._stop_event.set()
        self._pause_event.set()  # unblock if paused
        if self._thread:
            self._thread.join(timeout=5.0)
