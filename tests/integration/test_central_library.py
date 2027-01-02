"""One library for several drives: folders come and go, names stay."""

import os
import shutil
import sqlite3
from pathlib import Path

import numpy as np
import pytest
from PIL import Image
from test_people import AAI, BABA, NOBODY, StubFinder, photo

from photomanager.ai.null_provider import NullTagger
from photomanager.config.settings import Settings
from photomanager.data import legacy_import
from photomanager.data.album_repository import AlbumRepository
from photomanager.data.connection import get_write_connection
from photomanager.data.people_repository import PeopleRepository
from photomanager.data.photo_repository import PhotoRepository
from photomanager.data.schema import ensure_schema
from photomanager.data.share_repository import ShareRepository
from photomanager.data.source_repository import SourceRepository
from photomanager.data.tag_repository import TagRepository
from photomanager.domain.entities import Source
from photomanager.domain.enums import JobState, TagSource
from photomanager.domain.jobs import JobProgress
from photomanager.indexing import face_grouping
from photomanager.search.filters import FilterSet, Page
from photomanager.services import lifecycle, sources
from photomanager.services import people as people_svc
from photomanager.system import source_monitor
from photomanager.system.job_runner import JobRunner
from photomanager.system.source_monitor import SourceMonitor, Volume


class Mac:
    """A Mac with two photo drives, `red` and `blue`, mounted under a stand-in for /Volumes."""

    def __init__(self, tmp: Path) -> None:
        self.volumes, self.cupboard = tmp / "Volumes", tmp / "cupboard"
        self.cupboard.mkdir()
        self.ids: dict[str, str] = {}
        for name in ("red", "blue"):
            (self.volumes / name / "Photos").mkdir(parents=True)
            (self.volumes / name / ".id").write_text(name.upper())
        for i in range(3):
            photo(self.red / f"aai{i}.jpg", AAI)
            photo(self.blue / f"aai-b{i}.jpg", AAI)
        self.settings = Settings(data_dir=tmp / "mac", find_people=True)
        self.monitor, self.finder, self.runner = SourceMonitor(), StubFinder(), JobRunner()
        sources.open_library(self.settings)
        self.conn = get_write_connection(self.settings.db_path)
        self.photos, self.people = PhotoRepository(self.conn), PeopleRepository(self.conn)
        self.sources, self.shares = SourceRepository(self.conn), ShareRepository(self.conn)

    @property
    def red(self) -> Path:
        return self.volumes / "red" / "Photos"

    @property
    def blue(self) -> Path:
        return self.volumes / "blue" / "Photos"

    def volume_of(self, path: Path) -> Volume | None:
        mount = self.volumes / path.relative_to(self.volumes).parts[0]
        return Volume((mount / ".id").read_text(), mount.name, mount)

    def add(self, *folders: Path) -> list[Source]:
        added = [sources.add_folder(f, self.settings) for f in folders]
        self.sync()
        return added

    def sync(self) -> JobProgress:
        lifecycle.sync_now(self.settings, self.photos, NullTagger(), self.runner, self.finder)
        assert self.runner._thread is not None
        self.runner._thread.join()
        return self.runner.status()

    def unplug(self, name: str) -> bool:
        shutil.move(self.volumes / name, self.cupboard / name)
        return sources.refresh(self.settings, self.monitor)

    def plug_in(self, name: str, as_name: str | None = None) -> bool:
        shutil.move(self.cupboard / name, self.volumes / (as_name or name))
        return sources.refresh(self.settings, self.monitor)

    def library(self) -> list[str]:
        return sorted(p.filename for p in self.photos.query(FilterSet(), Page(limit=100)))

    def name(self, file: str, name: str) -> int:
        face = self.conn.execute(
            "SELECT f.id FROM face f JOIN photo p ON p.id = f.photo_id WHERE p.filename = ?", (file,)
        ).fetchone()["id"]
        person = people_svc.name_group([face], name, self.people)
        assert person is not None
        return person


@pytest.fixture
def mac(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Mac:
    made = Mac(tmp_path)
    monkeypatch.setattr(face_grouping, "looks_young", lambda v: np.zeros(len(v), bool))
    monkeypatch.setattr(source_monitor, "_VOLUMES", made.volumes)
    monkeypatch.setattr(source_monitor, "volume_of", made.volume_of)
    monkeypatch.setattr(sources, "volume_of", made.volume_of)
    monkeypatch.setattr(os.path, "ismount", lambda p: Path(p).parent == made.volumes)
    return made


def test_one_person_across_two_drives(mac: Mac) -> None:
    red, blue = mac.add(mac.red, mac.blue)
    assert (red.label, blue.label) == ("Photos on red", "Photos on blue")
    [group] = mac.people.unnamed(10)
    assert group.photo_count == 6
    aai = mac.name("aai0.jpg", "Aai")
    photo(mac.blue / "aai-new.jpg", AAI)
    mac.sync()
    assert mac.people.get(aai).photo_count == 7  # type: ignore[union-attr]
    assert mac.settings.db_path.parent == mac.settings.app_data_dir
    assert not list(mac.volumes.rglob("*.db"))  # nothing but thumbnails on the drives
    assert list((mac.red / ".piqshelf" / "thumbs").rglob("*.jpg"))


def test_unplugging_hides_photos_but_keeps_people(mac: Mac) -> None:
    mac.add(mac.red, mac.blue)
    aai = mac.name("aai0.jpg", "Aai")
    assert mac.unplug("red")
    assert not sources.refresh(mac.settings, mac.monitor)
    assert mac.library() == ["aai-b0.jpg", "aai-b1.jpg", "aai-b2.jpg"]
    assert [p.photo_count for p in mac.people.named()] == [6] and mac.people.count_here(aai) == 3
    assert len(mac.shares.photo_ids(aai, only_new=True)) == 3
    assert people_svc.person_photos(aai, Page(), mac.people)[1] == 3

    assert mac.sync().state == JobState.DONE  # a sync without the drive forgets nothing
    assert mac.plug_in("red")
    assert len(mac.library()) == 6 and mac.people.named()[0].id == aai


def test_drive_that_was_renamed(mac: Mac) -> None:
    mac.add(mac.red)
    aai = mac.name("aai0.jpg", "Aai")
    mac.unplug("red")
    assert mac.library() == []
    assert mac.plug_in("red", as_name="Family's 100% _photos_")
    photos = mac.people.photos_of(aai, Page())
    assert len(photos) == 3
    for p in photos:
        assert p.path.is_file() and Path(p.thumb_path or "").is_file()
    looked = mac.finder.looked
    mac.sync()
    assert mac.finder.looked == looked and len(mac.library()) == 3


def test_another_drive_with_the_same_name(mac: Mac) -> None:
    mac.add(mac.red)
    mac.unplug("red")
    (mac.volumes / "red" / "Photos").mkdir(parents=True)
    (mac.volumes / "red" / ".id").write_text("SOMEONE ELSE'S")
    sources.refresh(mac.settings, mac.monitor)
    assert mac.library() == []
    mac.sync()
    shutil.rmtree(mac.volumes / "red")
    mac.plug_in("red")
    assert len(mac.library()) == 3


def test_backup_drive_stands_in(mac: Mac) -> None:
    """The same photos on both drives are one photo, seen from whichever drive is here."""
    for p in mac.red.glob("*.jpg"):
        shutil.copy2(p, mac.blue / p.name)
    mac.add(mac.red, mac.blue)
    aai = mac.name("aai0.jpg", "Aai")
    assert mac.people.get(aai).photo_count == 6  # type: ignore[union-attr]
    for name in ("red", "blue"):
        mac.unplug(name)
        assert {"aai0.jpg", "aai1.jpg", "aai2.jpg"} <= set(mac.library())
        mac.sync()
        for p in mac.people.photos_of(aai, Page()):
            assert p.path.is_file() and Path(p.thumb_path or "").is_file()
        mac.plug_in(name)
        mac.sync()
    assert len(mac.photos.duplicates()) == 3 and mac.people.get(aai).photo_count == 6  # type: ignore[union-attr]


def test_removing_a_folder(mac: Mac) -> None:
    shutil.copy2(mac.red / "aai0.jpg", mac.blue / "aai0.jpg")
    red, blue = mac.add(mac.red, mac.blue)
    aai = mac.name("aai0.jpg", "Aai")
    first = mac.photos.query(FilterSet(), Page())[0].id
    mac.conn.execute("INSERT INTO print_album(id, name, paper_size, created_at, updated_at) VALUES (1, 'x', 'A4', 0, 0)")
    mac.conn.execute("INSERT INTO print_page(id, print_album_id, position, template_id) VALUES (1, 1, 0, 'a4-1-full')")
    mac.conn.execute("INSERT INTO placement(page_id, slot_index, photo_id) VALUES (1, 0, ?)", (first,))
    mac.conn.commit()
    before = sorted(mac.red.glob("*.jpg"))
    sources.remove_folder(red.id, mac.settings)
    assert mac.library() == ["aai-b0.jpg", "aai-b1.jpg", "aai-b2.jpg", "aai0.jpg"]
    assert mac.people.get(aai).photo_count == 4  # type: ignore[union-attr]
    assert sorted(mac.red.glob("*.jpg")) == before
    assert mac.conn.execute("PRAGMA foreign_key_check").fetchall() == []
    assert [s.id for s, _ in sources.list_folders(mac.settings)] == [blue.id]


def test_folders_that_overlap(mac: Mac) -> None:
    mac.add(mac.red)
    (mac.red / "2024").mkdir()
    with pytest.raises(ValueError, match="already part of Photos on red"):
        sources.add_folder(mac.red / "2024", mac.settings)
    with pytest.raises(ValueError, match="already in your library"):
        sources.add_folder(mac.volumes / "red", mac.settings)
    assert sources.add_folder(mac.red, mac.settings).id == mac.sources.all()[0].id
    with pytest.raises(ValueError, match="Is the drive connected"):
        sources.add_folder(mac.volumes / "green", mac.settings)


def test_drive_that_cannot_be_written_to(mac: Mac, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(sources, "_can_write", lambda p: False)
    mac.add(mac.red)
    assert not (mac.red / ".piqshelf").exists()
    assert all(mac.settings.thumbs_dir in Path(p.thumb_path or "").parents for p in mac.photos.query(FilterSet(), Page()))


def test_drive_pulled_during_a_scan(mac: Mac, monkeypatch: pytest.MonkeyPatch) -> None:
    sources.add_folder(mac.red, mac.settings)
    sources.add_folder(mac.blue, mac.settings)
    original, calls = lifecycle.run_sync, []

    def pulled(root: Path, *args, **kw) -> None:  # type: ignore[no-untyped-def]
        calls.append(root)
        if root == mac.red and len([c for c in calls if c == mac.red]) == 1:
            shutil.move(mac.volumes / "red", mac.cupboard / "red")
        original(root, *args, **kw)

    monkeypatch.setattr(lifecycle, "run_sync", pulled)
    status = mac.sync()
    assert status.state == JobState.ERROR
    sources.refresh(mac.settings, mac.monitor)
    args = (mac.settings, mac.photos, NullTagger(), mac.runner, mac.finder)
    lifecycle.resume_pending(*args)
    mac.runner._thread.join()  # type: ignore[union-attr]
    assert len(mac.library()) == 3
    mac.plug_in("red")
    assert lifecycle.resume_pending(*args)
    mac.runner._thread.join()  # type: ignore[union-attr]
    assert len(mac.library()) == 6 and not any(s.unfinished for s in mac.sources.all())


def test_daily_backup(mac: Mac) -> None:
    mac.add(mac.red)
    folder = mac.settings.app_data_dir / "Backups"
    [only] = folder.glob("*.db")
    mac.sync()
    assert list(folder.glob("*.db")) == [only]
    copy = sqlite3.connect(only)
    assert copy.execute("SELECT COUNT(*) FROM photo").fetchone()[0] == 3
    copy.close()
    for day in ("2024-01-01", "2024-01-02"):
        shutil.copy(only, folder / f"library-{day}.db")
    os.utime(only, (1, 1))
    assert sources.back_up(mac.settings) is not None
    assert sorted(p.name for p in folder.iterdir()) == ["library-2024-01-02.db", only.name]


# ---- libraries from older versions, kept beside the photos ----


def old_library(folder: Path, files: dict[str, tuple[int, int, int]], person: str | None) -> Path:
    """What 0.2 left in `.piqshelf`: tags, an album, a print and a named person."""
    index = folder / ".piqshelf" / "index.db"
    index.parent.mkdir(exist_ok=True)
    conn = get_write_connection(index)
    ensure_schema(conn)
    repo, tags, people = PhotoRepository(conn), TagRepository(conn), PeopleRepository(conn)
    from photomanager.indexing.pipeline import process_file

    settings = Settings(data_dir=folder / ".piqshelf")
    finder = StubFinder()
    ids = []
    for name, color in files.items():
        made = process_file(photo(folder / name, color), repo, NullTagger(), settings, conn)
        with Image.open(folder / name) as img:
            people.record([(made.id, finder.find(img.convert("RGB")))])
        ids.append(made.id)
    tags.add(ids[0], tags.get_or_create("Diwali").id, TagSource.MANUAL)
    repo.set_favorite(ids[0], True)
    album = AlbumRepository(conn).create("Best")
    AlbumRepository(conn).add_photo(album.id, ids[1])
    conn.execute(
        "INSERT INTO print_album(id, name, source_album_id, paper_size, created_at, updated_at) VALUES (1, 'Book', ?, 'A4', 0, 0)",
        (album.id,),
    )
    conn.execute("INSERT INTO print_page(id, print_album_id, position, template_id) VALUES (1, 1, 0, 'a4-1-full')")
    conn.execute("INSERT INTO placement(page_id, slot_index, photo_id) VALUES (1, 0, ?)", (ids[1],))
    if person:
        who = people.create(person)
        for photo_id in ids:
            people.assign(people.faces_in(photo_id)[0].id, who)
        ShareRepository(conn).mark(who, ids[:1])
    conn.commit()
    conn.close()
    return index


def test_old_libraries_move_in_and_merge(mac: Mac) -> None:
    (mac.red / "aai0.jpg").unlink()
    first = old_library(mac.red, {"aai0.jpg": AAI, "red.jpg": AAI}, "Aai")
    second = old_library(mac.blue, {"blue.jpg": AAI, "other.jpg": AAI}, "AAI")
    shutil.copy2(mac.red / "red.jpg", mac.blue / "same-as-red.jpg")
    mac.add(mac.red, mac.blue)

    [aai] = mac.people.named()
    assert (aai.name or "").lower() == "aai" and aai.photo_count == 9
    tags = TagRepository(mac.conn)
    diwali = mac.photos.query(FilterSet(tags=["diwali"]), Page())
    assert sorted(p.filename for p in diwali) == ["aai0.jpg", "blue.jpg"] and all(p.favorite for p in diwali)
    assert [(t.name, n) for t, n in tags.all_tags()] == [("Diwali", 2)]
    assert [(a.name, n) for a, n in AlbumRepository(mac.conn).list_all()] == [("Best", 1), ("Best", 1)]
    prints = mac.conn.execute(
        "SELECT p.filename FROM placement l JOIN print_page g ON g.id = l.page_id JOIN print_album b ON b.id = g.print_album_id "
        "JOIN album a ON a.id = b.source_album_id JOIN photo p ON p.id = l.photo_id ORDER BY 1"
    ).fetchall()
    # red.jpg is on both drives, so it may go by either name
    assert [r[0] for r in prints] in (["other.jpg", "red.jpg"], ["other.jpg", "same-as-red.jpg"])
    assert len(mac.shares.photo_ids(aai.id, only_new=True)) == 7  # two were sent before
    assert [len(g) for g in mac.photos.duplicates()] == [2]
    assert mac.conn.execute("PRAGMA foreign_key_check").fetchall() == []
    for index in (first, second):
        assert not index.exists() and index.with_name(legacy_import.MOVED_NAME).is_file()
    assert not (mac.settings.app_data_dir / "importing.db").exists()
    mac.sync()
    assert mac.people.named()[0].photo_count == 9


def test_old_library_from_the_first_version(mac: Mac) -> None:
    index = mac.red / ".piqshelf" / "index.db"
    index.parent.mkdir()
    old = sqlite3.connect(index)
    old.executescript(
        "CREATE TABLE photo (id INTEGER PRIMARY KEY, content_hash TEXT NOT NULL UNIQUE, path TEXT NOT NULL, "
        "filename TEXT NOT NULL, mtime INTEGER NOT NULL, filesize INTEGER NOT NULL, taken_at INTEGER, latitude REAL, "
        "longitude REAL, place TEXT, camera TEXT, width INTEGER, height INTEGER, thumb_path TEXT, "
        "favorite INTEGER NOT NULL DEFAULT 0, status TEXT NOT NULL DEFAULT 'pending', indexed_at INTEGER, embedding BLOB);"
        "CREATE TABLE tag (id INTEGER PRIMARY KEY, name TEXT NOT NULL, name_lower TEXT NOT NULL UNIQUE);"
        "CREATE TABLE photo_tag (photo_id INTEGER NOT NULL, tag_id INTEGER NOT NULL, source TEXT NOT NULL DEFAULT 'manual', PRIMARY KEY (photo_id, tag_id));"
    )
    from photomanager.indexing.hasher import compute_hash

    p = mac.red / "aai1.jpg"
    st = p.stat()
    old.execute(
        "INSERT INTO photo(id, content_hash, path, filename, mtime, filesize, status, favorite) VALUES (7, ?, ?, 'aai1.jpg', ?, ?, 'indexed', 1)",
        (compute_hash(p), str(p), int(st.st_mtime), st.st_size),
    )
    old.execute("INSERT INTO tag VALUES (3, 'गणपती', 'गणपती')")
    old.execute("INSERT INTO photo_tag VALUES (7, 3, 'manual')")
    old.commit()
    old.close()
    mac.settings.legacy_source = mac.red
    mac.settings.save()
    sources.open_library(mac.settings)
    assert mac.settings.legacy_source is None
    assert sources.refresh(mac.settings, mac.monitor)
    assert lifecycle.resume_pending(mac.settings, mac.photos, NullTagger(), mac.runner, mac.finder)
    mac.runner._thread.join()  # type: ignore[union-attr]
    assert mac.runner.status().state == JobState.DONE
    [tagged] = mac.photos.query(FilterSet(tags=["गणपती"]), Page())
    assert tagged.filename == "aai1.jpg" and tagged.favorite and len(mac.library()) == 3
    assert mac.people.unnamed(5)[0].photo_count == 3
    assert mac.sources.all()[0].volume_id == "RED"


def test_import_is_all_or_nothing(mac: Mac, monkeypatch: pytest.MonkeyPatch) -> None:
    index = old_library(mac.red, {"x.jpg": AAI, "y.jpg": BABA}, "Aai")
    source = sources.add_folder(mac.red, mac.settings)

    def broken(*_: object) -> None:
        raise KeyboardInterrupt  # the app is closed halfway

    original = legacy_import._merge_people
    monkeypatch.setattr(legacy_import, "_merge_people", broken)
    with pytest.raises(KeyboardInterrupt):
        legacy_import.import_legacy(mac.conn, index, source.id, mac.settings.app_data_dir)
    assert mac.photos.count(FilterSet()) == 0 and index.exists()
    monkeypatch.setattr(legacy_import, "_merge_people", original)
    mac.sync()
    assert mac.people.named()[0].name == "Aai" and not index.exists()


def test_damaged_old_library(mac: Mac) -> None:
    index = mac.red / ".piqshelf" / "index.db"
    index.parent.mkdir()
    index.write_bytes(b"not a database" * 500)
    sources.add_folder(mac.red, mac.settings)
    status = mac.sync()
    assert status.state == JobState.ERROR and "couldn't be read" in (status.current_file or "")
    assert index.exists()
    assert mac.sync().state == JobState.DONE and len(mac.library()) == 3


def test_nobody_in_the_picture(mac: Mac) -> None:
    photo(mac.red / "view.jpg", NOBODY)
    mac.add(mac.red)
    assert len(mac.library()) == 4 and mac.people.unseen_count() == 0
