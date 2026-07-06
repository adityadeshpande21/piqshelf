import threading
import time

from photomanager.domain.enums import JobKind, JobState
from photomanager.domain.jobs import JobProgress
from photomanager.system.job_runner import JobRunner


def test_status_reflects_live_progress_during_run() -> None:
    """Regression test: status() must observe in-progress mutations made by the
    running job, not just a stale snapshot taken when the job started."""
    seen_done_values: list[int] = []

    def job(progress: JobProgress, pause_event: threading.Event) -> None:
        progress.total = 3
        for i in range(3):
            progress.done = i + 1
            time.sleep(0.05)

    runner = JobRunner()
    runner.submit(job, JobKind.SCAN)

    deadline = time.monotonic() + 2.0
    while runner.is_running() and time.monotonic() < deadline:
        seen_done_values.append(runner.status().done)
        time.sleep(0.03)

    # Wait for completion and confirm the final state landed.
    for _ in range(50):
        if runner.status().state == JobState.DONE:
            break
        time.sleep(0.03)

    assert runner.status().state == JobState.DONE
    assert runner.status().done == 3
    # At least one poll during the run must have observed an intermediate value,
    # proving status() tracked live mutations rather than jumping 0 -> 3.
    assert any(0 < v < 3 for v in seen_done_values)


def test_pause_and_resume_update_state_on_live_progress() -> None:
    release = threading.Event()

    def job(progress: JobProgress, pause_event: threading.Event) -> None:
        progress.total = 1
        pause_event.wait()
        release.wait(timeout=5.0)
        progress.done = 1

    runner = JobRunner()
    runner.submit(job, JobKind.SYNC)

    # Give the worker a moment to start and reach pause_event.wait().
    time.sleep(0.05)
    runner.pause()
    assert runner.status().state == JobState.PAUSED

    runner.resume()
    assert runner.status().state == JobState.RUNNING

    release.set()
    for _ in range(50):
        if runner.status().state == JobState.DONE:
            break
        time.sleep(0.03)

    assert runner.status().state == JobState.DONE
    assert runner.status().done == 1
