from __future__ import annotations

import copy
import threading
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass

from photomanager.domain.enums import JobKind, JobState
from photomanager.domain.jobs import JobProgress, JobStopped, WaitingJob

Job = Callable[[JobProgress, threading.Event], None]


class Control(threading.Event):
    """Set while work may go on. Jobs call wait() between two photos: it holds them while the
    user has paused, and ends them once the user stops the job."""

    def __init__(self) -> None:
        super().__init__()
        self.stopped = False
        self.set()

    def wait(self, timeout: float | None = None) -> bool:
        going = super().wait(timeout)
        if self.stopped:
            raise JobStopped
        return going

    def stop(self) -> None:
        self.stopped = True
        self.set()


@dataclass
class _Entry:
    key: str
    kind: JobKind
    label: str
    job: Job
    background: bool


class JobRunner:
    """Does one job at a time, because a drive is read fastest that way. Jobs are done in the
    order they came in, except that long background work (finding people, looking at photos)
    steps aside for anything else and carries on afterwards."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._waiting: deque[_Entry] = deque()
        self._current: _Entry | None = None
        self._control = Control()
        self._thread: threading.Thread | None = None
        self._progress = JobProgress(kind=JobKind.SCAN, state=JobState.DONE)
        self._count = 0

    def status(self) -> JobProgress:
        # A copy taken at read time: the running job changes the original in place.
        with self._lock:
            return copy.copy(self._progress)

    @property
    def finished(self) -> int:
        """How many jobs have ended. Tells a page that something may have changed."""
        return self._count

    def is_running(self) -> bool:
        with self._lock:
            return self._current is not None or bool(self._waiting)

    def waiting(self) -> list[WaitingJob]:
        with self._lock:
            return [WaitingJob(e.key, e.kind, e.label) for e in self._waiting]

    def has(self, key: str) -> bool:
        """Waiting, or being done now. `key` may be the beginning of one."""
        with self._lock:
            return any(e.key.startswith(key) for e in (*self._waiting, *([self._current] if self._current else ())))

    def submit(
        self, job: Job, kind: JobKind, label: str = "", key: str | None = None, background: bool = False
    ) -> bool:
        """Adds a job to the queue. The same job (by key) is never waiting twice."""
        entry = _Entry(key or f"{kind.value}:{id(job)}", kind, label, job, background)
        with self._lock:
            if any(e.key == entry.key for e in self._waiting):
                return False
            if background:
                if self._current is not None and self._current.key == entry.key and not self._control.stopped:
                    return False
                self._waiting.append(entry)
            else:
                ahead = sum(not e.background for e in self._waiting)
                self._waiting.insert(ahead, entry)
                current = self._current
                if current is not None and current.background and not self._control.stopped:
                    if not any(e.key == current.key for e in self._waiting):
                        self._waiting.insert(ahead + 1, current)
                    self._control.stop()
            if self._thread is None:
                self._thread = threading.Thread(target=self._work, daemon=True, name="jobs")
                self._thread.start()
        return True

    def _work(self) -> None:
        while True:
            with self._lock:
                if not self._waiting:
                    self._current = None
                    self._thread = None
                    return
                entry = self._current = self._waiting.popleft()
                control = self._control = Control()
                progress = self._progress = JobProgress(
                    kind=entry.kind, state=JobState.RUNNING, label=entry.label
                )
            try:
                entry.job(progress, control)
                ended = JobState.DONE
            except JobStopped:
                ended = JobState.STOPPED
            except Exception as exc:
                progress.error_count += 1
                progress.current_file = str(exc)
                ended = JobState.ERROR
            with self._lock:
                progress.state = ended
                self._count += 1

    def pause(self) -> None:
        with self._lock:
            if self._current is not None:
                self._control.clear()
                self._progress.state = JobState.PAUSED

    def resume(self) -> None:
        with self._lock:
            if self._progress.state == JobState.PAUSED:
                self._progress.state = JobState.RUNNING
            self._control.set()

    def stop(self, key: str | None = None) -> None:
        """Ends the job being done now, or every job whose key begins like this."""
        with self._lock:
            if key is not None:
                self._waiting = deque(e for e in self._waiting if not e.key.startswith(key))
                if self._current is None or not self._current.key.startswith(key):
                    return
            if self._current is not None:
                self._control.stop()

    def join(self) -> None:
        """Waits until there is nothing left to do."""
        while self.is_running():
            with self._lock:
                thread = self._thread
            if thread is not None:
                thread.join(0.05)

    def stop_all(self, wait: float = 5.0) -> None:
        with self._lock:
            self._waiting.clear()
            thread = self._thread
            if self._current is not None:
                self._control.stop()
        if thread is not None and thread is not threading.current_thread():
            thread.join(timeout=wait)
