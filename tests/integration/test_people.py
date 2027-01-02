"""People from scan to naming, with a stand-in face finder: the colour of a photo's left and
right half says who is there, so no models are needed."""

import os
import threading
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

from photomanager.config.settings import Settings
from photomanager.data.connection import get_write_connection
from photomanager.data.people_repository import PeopleRepository
from photomanager.data.photo_repository import PhotoRepository
from photomanager.data.schema import ensure_schema
from photomanager.domain.enums import JobKind, JobState
from photomanager.domain.faces import FoundFace
from photomanager.domain.jobs import JobProgress
from photomanager.indexing import face_grouping
from photomanager.search.filters import FilterSet, Page
from photomanager.services import people as svc
from photomanager.services import sources
from photomanager.services.work import Work
from photomanager.system.job_runner import JobRunner

AAI, BABA, NOBODY = (200, 0, 0), (0, 0, 200), (255, 255, 255)


class StubFinder:
    def __init__(self) -> None:
        self.ready = False
        self.looked = 0
        self.fail_after: int | None = None

    def is_ready(self) -> bool:
        return self.ready

    def fetch(self, on_progress=lambda *_: None) -> None:  # type: ignore[no-untyped-def]
        on_progress(1, 2)
        self.ready = True

    def find(self, image: Image.Image) -> list[FoundFace]:
        self.looked += 1
        if self.fail_after is not None and self.looked > self.fail_after:
            raise KeyboardInterrupt  # the app is closed
        faces = []
        for side, x in ((0, 0.1), (1, 0.6)):
            r, g, b = image.getpixel((image.width * (1 + 2 * side) // 4, image.height // 2))
            if min(r, g, b) > 200:
                continue
            base = np.zeros(128)
            base[0 if r > b else 1] = 1
            noise = np.random.default_rng(self.looked).standard_normal(128) * 0.03
            v = (base + noise) / np.linalg.norm(base + noise)
            faces.append(FoundFace(x, 0.3, 0.3, 0.4, 0.95, 120, 0.0, v.astype(np.float16).tobytes()))
        return faces


def photo(path: Path, left: tuple[int, int, int], right: tuple[int, int, int] = NOBODY) -> Path:
    img = Image.new("RGB", (400, 300), left)
    img.paste(right, (200, 0, 400, 300))
    img.save(path, quality=95, comment=f"{path.name} {left}")  # every file is different
    return path


class StubModel:
    """A picture model that knows five colours. Words and pictures meet when they name one."""

    names = ("red", "green", "blue", "yellow", "black")
    colors = np.array([[200, 0, 0], [0, 200, 0], [0, 0, 200], [200, 200, 0], [0, 0, 0]], np.float32)

    def __init__(self) -> None:
        self.ready, self.looked = False, 0

    def is_ready(self) -> bool:
        return self.ready

    def fetch(self, on_progress=lambda *_: None) -> None:  # type: ignore[no-untyped-def]
        on_progress(1, 1)
        self.ready = True

    def _vector(self, parts: np.ndarray) -> np.ndarray:
        found = np.zeros(768, np.float32)
        found[:5] = parts
        found[5] = 0.05
        return found / np.linalg.norm(found)

    def pictures(self, images):  # type: ignore[no-untyped-def]
        self.looked += len(images)
        out = []
        for image in images:
            pixel = np.asarray(image.convert("RGB").resize((1, 1)), np.float32)[0, 0]
            out.append(self._vector(np.maximum(0, 1 - np.abs(self.colors - pixel).sum(1) / 260)))
        return np.stack(out)

    def words(self, texts):  # type: ignore[no-untyped-def]
        return np.stack([self._vector(np.array([float(n in t) for n in self.names])) for t in texts])

    def certainty(self, likeness: np.ndarray) -> np.ndarray:
        return np.clip(likeness, 0, 1) ** 8


class Library:
    def __init__(self, tmp: Path) -> None:
        self.root = tmp / "drive"
        self.root.mkdir()
        for i in range(4):
            photo(self.root / f"aai{i}.jpg", AAI)
            photo(self.root / f"baba{i}.jpg", BABA)
        photo(self.root / "both.jpg", AAI, BABA)
        photo(self.root / "view.jpg", NOBODY)
        self.settings = Settings(data_dir=tmp / "mac", find_people=True)
        sources.open_library(self.settings)
        sources.add_folder(self.root, self.settings)
        self.conn = get_write_connection(self.settings.db_path)
        self.photos, self.people = PhotoRepository(self.conn), PeopleRepository(self.conn)
        self.finder, self.runner = StubFinder(), JobRunner()
        self.work = Work(self.settings, self.runner, self.finder, StubModel())

    def sync(self) -> JobProgress:
        self.work.check(everything=True)
        self.runner.join()
        return self.runner.status()

    def names(self, person_id: int) -> set[str]:
        return {p.filename for p in self.people.photos_of(person_id, Page(limit=100))}

    def call(self, colour: str, name: str) -> int:
        """Names the group that holds the photo <colour>0.jpg."""
        group = next(g for g in self.people.unnamed(10) if f"{colour}0.jpg" in self.names(g.id))
        person = svc.name_group(self.people.sample_faces(group.id), name, self.people)
        assert person is not None
        return person


@pytest.fixture
def lib(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Library:
    monkeypatch.setattr(face_grouping, "looks_young", lambda v: np.zeros(len(v), bool))
    monkeypatch.setattr(Settings, "save", lambda self: None)
    return Library(tmp_path)


def test_scan_finds_and_groups_people(lib: Library) -> None:
    status = lib.sync()
    assert (status.state, status.kind, status.error_count) == (JobState.DONE, JobKind.GROUP, 0)
    groups = lib.people.unnamed(10)
    assert [g.photo_count for g in groups] == [5, 5] and lib.people.unnamed_count() == 2
    assert lib.people.named() == []
    assert lib.people.unseen_count() == 0

    looked = lib.finder.looked
    lib.sync()
    assert lib.finder.looked == looked  # nothing new: nothing is looked at again
    assert [g.id for g in lib.people.unnamed(10)] == [g.id for g in groups]


def test_no_people_unless_wanted(lib: Library) -> None:
    lib.settings.find_people = False
    lib.sync()
    assert lib.finder.looked == 0 and not lib.finder.ready
    lib.work.find_people()
    lib.runner.join()
    assert lib.settings.find_people and lib.people.unnamed_count() == 2


def test_naming_and_new_photos(lib: Library) -> None:
    lib.sync()
    aai = lib.call("aai", "  आई ")
    assert [(p.name, p.photo_count) for p in lib.people.named()] == [("आई", 5)]
    photo(lib.root / "aai-new.jpg", AAI)
    lib.sync()
    assert "aai-new.jpg" in lib.names(aai) and len(lib.names(aai)) == 6
    assert lib.people.unnamed_count() == 1


def test_people_together(lib: Library) -> None:
    lib.sync()
    aai, baba = lib.call("aai", "Aai"), lib.call("baba", "Baba")
    both = lib.photos.query(FilterSet(people=[aai, baba]), Page())
    assert [p.filename for p in both] == ["both.jpg"]
    assert lib.photos.count(FilterSet(people=[aai])) == 5


def test_same_name_joins_two_groups(lib: Library) -> None:
    lib.sync()
    first, second = lib.call("aai", "Aai"), lib.call("baba", "AAI")
    assert first == second
    [person] = lib.people.named()
    assert person.photo_count == 9  # in both.jpg only one face keeps the name
    faces = lib.people.faces_in(next(p.id for p in lib.photos.query(FilterSet(), Page()) if p.filename == "both.jpg"))
    assert sorted(f.person_id or 0 for f in faces) == [0, first]


def test_corrections_last(lib: Library) -> None:
    lib.sync()
    aai = lib.call("aai", "Aai")
    wrong = next(p.id for p in lib.people.photos_of(aai, Page()) if p.filename == "aai2.jpg")
    assert svc.not_this_person([wrong], aai, lib.people) == 1
    photo(lib.root / "aai-new.jpg", AAI)
    lib.sync()
    assert "aai2.jpg" not in lib.names(aai) and "aai-new.jpg" in lib.names(aai)
    assert lib.people.faces_in(wrong)[0].id not in svc.suggestions(aai, lib.people).faces

    # saying it is Aai after all
    svc.name_face(lib.people.faces_in(wrong)[0].id, "aai", lib.people)
    assert "aai2.jpg" in lib.names(aai)


def test_set_aside_people_stay_away(lib: Library) -> None:
    lib.sync()
    group = next(g for g in lib.people.unnamed(10) if "baba0.jpg" in lib.names(g.id))
    lib.people.set_hidden(group.id, True)
    photo(lib.root / "baba-new.jpg", BABA)
    lib.sync()
    assert lib.people.unnamed_count() == 1
    assert [(h.id, h.photo_count) for h in lib.people.hidden()] == [(group.id, 6)]


def test_suggests_an_unnamed_look_alike(lib: Library) -> None:
    lib.sync()
    aai = lib.call("aai", "Aai")
    with lib.conn:
        lib.conn.execute("UPDATE face SET person_id = NULL WHERE photo_id IN (SELECT id FROM photo WHERE filename IN ('aai1.jpg', 'aai3.jpg'))")
    found = svc.suggestions(aai, lib.people)
    asked = {lib.photos.get(lib.people.face(f).photo_id).filename for f in found.faces}  # type: ignore[union-attr]
    assert asked == {"aai1.jpg", "aai3.jpg"} and found.groups == []


def test_edited_photo_is_looked_at_again(lib: Library) -> None:
    lib.sync()
    aai = lib.call("aai", "Aai")
    p = photo(lib.root / "aai1.jpg", BABA)
    os.utime(p, (5, 5))
    lib.sync()
    assert "aai1.jpg" not in lib.names(aai) and len(lib.names(aai)) == 4


def test_missing_photos_are_not_counted(lib: Library) -> None:
    lib.sync()
    aai = lib.call("aai", "Aai")
    (lib.root / "aai0.jpg").rename(lib.root.parent / "aai0.jpg")
    lib.sync()
    assert lib.people.named()[0].photo_count == 4 and "aai0.jpg" not in lib.names(aai)
    (lib.root.parent / "aai0.jpg").rename(lib.root / "aai0.jpg")
    lib.sync()
    assert "aai0.jpg" in lib.names(aai)


def test_interrupted_run_carries_on(lib: Library, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("photomanager.indexing.face_pipeline._BATCH", 3)
    lib.finder.fail_after = 4
    progress, event = JobProgress(JobKind.FACES, JobState.RUNNING), threading.Event()
    event.set()
    lib.settings.find_people = False
    lib.sync()
    lib.settings.find_people = True
    with pytest.raises(KeyboardInterrupt):
        svc.people_job(lib.settings, lib.finder)(progress, event)
    assert lib.people.unseen_count() == 7 and svc.is_waiting(lib.settings, lib.photos)
    lib.finder.fail_after = None
    lib.work.carry_on()
    lib.runner.join()
    assert lib.people.unnamed_count() == 2 and not svc.is_waiting(lib.settings, lib.photos)


def test_face_pictures(lib: Library) -> None:
    lib.sync()
    faces = [f for g in lib.people.unnamed(10) for f in lib.people.sample_faces(g.id)]
    pictures = svc.face_pictures([*faces, 999_999], lib.settings)
    assert set(pictures) == set(faces)
    with Image.open(pictures[faces[0]]) as img:
        assert img.size == (200, 200)


def test_library_from_before_people(tmp_path: Path) -> None:
    conn = get_write_connection(tmp_path / "old.db")
    conn.executescript(
        "CREATE TABLE photo (id INTEGER PRIMARY KEY, content_hash TEXT NOT NULL UNIQUE, path TEXT NOT NULL, "
        "filename TEXT NOT NULL, mtime INTEGER NOT NULL, filesize INTEGER NOT NULL, taken_at INTEGER, latitude REAL, "
        "longitude REAL, place TEXT, camera TEXT, width INTEGER, height INTEGER, thumb_path TEXT, "
        "favorite INTEGER NOT NULL DEFAULT 0, status TEXT NOT NULL DEFAULT 'pending', indexed_at INTEGER, embedding BLOB);"
        "INSERT INTO photo(content_hash, path, filename, mtime, filesize, status, favorite) VALUES ('a', '/x.jpg', 'x.jpg', 1, 1, 'indexed', 1);"
    )
    ensure_schema(conn)
    assert PeopleRepository(conn).unseen_count() == 1
    assert PhotoRepository(conn).outdated_count() == 1
    assert PhotoRepository(conn).get(1).favorite  # type: ignore[union-attr]


def test_few_new_photos_in_a_large_library(lib: Library, monkeypatch: pytest.MonkeyPatch) -> None:
    """New faces join people and unnamed groups, and nothing that exists is rebuilt."""
    lib.sync()
    aai = lib.call("aai", "Aai")
    [baba] = lib.people.unnamed(10)
    monkeypatch.setattr("photomanager.indexing.face_pipeline._LARGE", 5)
    monkeypatch.setattr("photomanager.indexing.face_pipeline._FEW", 0.5)
    photo(lib.root / "both-new.jpg", AAI, BABA)
    lib.sync()
    assert "both-new.jpg" in lib.names(aai)
    assert [(g.id, g.photo_count) for g in lib.people.unnamed(10)] == [(baba.id, 6)]

    # when many have come in, everything is sorted again
    monkeypatch.setattr("photomanager.indexing.face_pipeline._FEW", 0.1)
    photo(lib.root / "baba-new.jpg", BABA)
    lib.sync()
    [again] = lib.people.unnamed(10)
    assert again.id != baba.id and again.photo_count == 7
    assert "both-new.jpg" in lib.names(aai)


def test_dogs_are_not_people(lib: Library) -> None:
    lib.sync()
    from photomanager.data.tag_repository import TagRepository

    tags = TagRepository(lib.conn)
    dog = tags.get_or_create("Dog")
    groups = lib.people.unnamed(10)
    for p in lib.photos.query(FilterSet(people=[groups[0].id]), Page()):
        tags.add(p.id, dog.id)
    assert lib.people.set_aside_who_is_nobody(["Dog"]) == 1
    assert [g.id for g in lib.people.unnamed(10)] == [groups[1].id]
    lib.people.set_hidden(groups[0].id, False)  # the user wants to see them after all
    assert lib.people.set_aside_who_is_nobody(["Dog"]) == 0 and len(lib.people.unnamed(10)) == 2
