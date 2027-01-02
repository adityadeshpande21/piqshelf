"""Scanning any folder, in a queue, and what each scan found."""

import threading
import time
from pathlib import Path

import numpy as np
import pytest
from test_people import AAI, BABA, NOBODY, StubFinder, StubModel, photo

from photomanager.config.settings import Settings
from photomanager.data.connection import get_write_connection
from photomanager.data.photo_repository import PhotoRepository
from photomanager.data.source_repository import SourceRepository
from photomanager.domain.entities import Source
from photomanager.domain.enums import JobKind, JobState, ScanMode
from photomanager.domain.jobs import JobProgress
from photomanager.indexing import face_grouping
from photomanager.services import sources
from photomanager.services.views import Views, folders_in, photos_in
from photomanager.services.work import Work
from photomanager.system.job_runner import JobRunner

GREEN = (0, 200, 0)


class Home:
    def __init__(self, tmp: Path) -> None:
        self.family, self.phone = tmp / "Family", tmp / "Phone"
        for rel, color in (("2023/Goa/a.jpg", AAI), ("2023/Goa/Beach/b.jpg", BABA), ("2023/c.jpg", GREEN), ("2024/d.jpg", NOBODY)):
            (self.family / rel).parent.mkdir(parents=True, exist_ok=True)
            photo(self.family / rel, color)
        self.phone.mkdir()
        photo(self.phone / "p.jpg", AAI)
        self.settings = Settings(data_dir=tmp / "mac")
        self.runner, self.finder, self.model = JobRunner(), StubFinder(), StubModel()
        sources.open_library(self.settings)
        self.work = Work(self.settings, self.runner, self.finder, self.model)
        self.views = Views(self.settings, self.model)
        self.conn = get_write_connection(self.settings.db_path)
        self.photos, self.sources = PhotoRepository(self.conn), SourceRepository(self.conn)

    def add(self, folder: Path) -> Source:
        return sources.add_folder(folder, self.settings)

    def scan(self, source: Source, rel: str = "", mode: ScanMode = ScanMode.NEW) -> None:
        self.work.scan(source.id, rel, mode)
        self.runner.join()

    def tree(self, source: Source, rel: str = "") -> dict[str, int]:
        return {f.rel: f.photos for f in folders_in(self.views.folder_counts(), source.id, rel)}


@pytest.fixture
def home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Home:
    monkeypatch.setattr(face_grouping, "looks_young", lambda v: np.zeros(len(v), bool))
    return Home(tmp_path)


def test_folders_with_everything_below_them(home: Home) -> None:
    family = home.add(home.family)
    home.scan(family)
    assert home.tree(family) == {"2023/": 3, "2024/": 1}
    assert home.tree(family, "2023/") == {"2023/Goa/": 2}
    assert photos_in(home.views.folder_counts(), family.id) == 4
    (home.family / "2023/Goa/a.jpg").rename(home.family / "2024/a.jpg")
    home.scan(family)
    assert home.tree(family) == {"2023/": 2, "2024/": 2}


def test_folders_get_different_colours(home: Home) -> None:
    assert home.add(home.family).color != home.add(home.phone).color


def test_scanning_one_folder_leaves_the_others_alone(home: Home) -> None:
    family = home.add(home.family)
    home.scan(family)
    photo(home.family / "2023/Goa/new.jpg", BABA)
    photo(home.family / "2024/fresh.jpg", BABA)
    (home.family / "2024/d.jpg").unlink()
    home.scan(family, "2023/")
    assert home.tree(family) == {"2023/": 4, "2024/": 1}
    run = sources.recent_scans(home.settings)[0]
    assert (run.rel, run.state, run.added, run.missing) == ("2023/", "done", 1, 0)
    home.scan(family, "2024/")
    run = sources.recent_scans(home.settings)[0]
    assert (run.added, run.missing) == (1, 1) and home.tree(family)["2024/"] == 1
    # a folder was last checked when it, or a folder around it, was scanned
    assert sources.scan_state(family, "2024/", home.settings)[0] == run
    assert sources.scan_state(family, "", home.settings)[0].rel == ""  # type: ignore[union-attr]


def test_a_folder_that_was_deleted(home: Home) -> None:
    family = home.add(home.family)
    home.scan(family)
    (home.family / "2024/d.jpg").unlink()
    (home.family / "2024").rmdir()
    home.scan(family, "2024/")
    assert home.tree(family) == {"2023/": 3}


def test_checking_again_opens_nothing(home: Home, monkeypatch: pytest.MonkeyPatch) -> None:
    family = home.add(home.family)
    home.scan(family)
    opened: list[Path] = []
    from photomanager.indexing import sync

    original = sync.process_file
    monkeypatch.setattr(sync, "process_file", lambda p, *a: (opened.append(p), original(p, *a))[1])
    home.scan(family)
    assert opened == []
    home.scan(family, mode=ScanMode.ALL)
    assert len(opened) == 4


def test_files_that_cannot_be_read(home: Home) -> None:
    family = home.add(home.family)
    (home.family / "2023/broken.jpg").write_bytes(b"not a picture")
    (home.family / "2024/empty.jpg").touch()
    home.scan(family)
    assert sources.recent_scans(home.settings)[0].failed == 2
    found = sources.problems(family, "", home.settings)
    assert {p.path.name: p.reason for p in found} == {
        "broken.jpg": "This isn't a picture, or it is damaged", "empty.jpg": "The file is empty",
    }
    assert sources.scan_state(family, "2024/", home.settings)[1] == 1
    photo(home.family / "2023/broken.jpg", AAI)
    (home.family / "2024/empty.jpg").unlink()
    home.scan(family)
    assert sources.problems(family, "", home.settings) == [] and len(home.tree(family)) == 2


def test_folders_that_check_themselves(home: Home) -> None:
    family, phone = home.add(home.family), home.add(home.phone)
    assert home.work.check() == 2
    home.runner.join()
    sources.set_auto_check(phone.id, False, home.settings)
    assert home.work.check() == 1
    home.runner.join()
    assert home.work.check(everything=True) == 2
    home.runner.join()
    assert [r.source_id for r in sources.recent_scans(home.settings, 1)] in ([family.id], [phone.id])


def test_names_and_corrections_survive_looking_again(home: Home) -> None:
    home.settings.find_people = True
    family = home.add(home.family)
    home.scan(family)
    from photomanager.data.people_repository import PeopleRepository

    people = PeopleRepository(home.conn)
    face = home.conn.execute("SELECT f.id FROM face f JOIN photo p ON p.id = f.photo_id WHERE p.filename = 'a.jpg'").fetchone()[0]
    from photomanager.services import people as people_svc

    aai = people_svc.name_face(face, "Aai", people)
    looked = home.finder.looked
    home.work.again(family.id, "2023/", people=True)
    home.runner.join()
    assert home.finder.looked == looked + 3  # only the photos in that folder
    assert aai is not None and people.get(aai).photo_count == 1  # type: ignore[union-attr]


# ---- the queue ----


def test_scans_go_before_background_work_which_carries_on() -> None:
    runner, done, busy = JobRunner(), [], threading.Event()

    def slow(progress: JobProgress, control: threading.Event) -> None:
        busy.set()
        for _ in range(400):
            control.wait()
            time.sleep(0.005)
            if "scan" in done:
                break
        done.append("people")

    runner.submit(slow, JobKind.FACES, key="people", background=True)
    busy.wait(2)
    runner.submit(lambda p, c: done.append("scan"), JobKind.SCAN, "Phone", key="scan")
    assert not runner.submit(lambda p, c: None, JobKind.SCAN, key="scan")
    assert [w.key for w in runner.waiting()] == ["scan", "people"]
    runner.join()
    assert done == ["scan", "people"] and runner.status().state == JobState.DONE


def test_stopping_and_taking_out() -> None:
    runner, started, done = JobRunner(), threading.Event(), []

    def endless(progress: JobProgress, control: threading.Event) -> None:
        started.set()
        while True:
            control.wait()
            time.sleep(0.005)

    runner.submit(endless, JobKind.SCAN, key="a")
    runner.submit(lambda p, c: done.append("b"), JobKind.SCAN, key="b")
    runner.submit(lambda p, c: done.append("c"), JobKind.SCAN, key="c")
    started.wait(2)
    runner.stop("b")
    runner.pause()
    assert runner.status().state == JobState.PAUSED
    runner.stop()  # also works while paused
    runner.join()
    assert done == ["c"] and not runner.is_running()


def test_a_job_that_fails_does_not_hold_up_the_next() -> None:
    runner, done = JobRunner(), []

    def broken(progress: JobProgress, control: threading.Event) -> None:
        raise OSError("the drive went away")

    runner.submit(broken, JobKind.SCAN, key="a")
    runner.submit(lambda p, c: done.append(1), JobKind.SCAN, key="b")
    runner.join()
    assert done == [1] and runner.finished == 2
