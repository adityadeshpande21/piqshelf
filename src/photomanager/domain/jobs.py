from __future__ import annotations

from dataclasses import dataclass

from photomanager.domain.enums import JobKind, JobState


@dataclass
class JobProgress:
    kind: JobKind
    state: JobState
    done: int = 0
    total: int | None = None
    current_file: str | None = None
    eta_seconds: float | None = None
    error_count: int = 0
    label: str = ""  # what it works on, such as the name of a folder


@dataclass(frozen=True)
class WaitingJob:
    key: str
    kind: JobKind
    label: str


class JobStopped(Exception):
    """The user stopped this job."""
