"""Functions, festivals, trips and outings, worked out from dates, places, folders and tags."""

from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from photomanager.config.settings import Settings
from photomanager.data.connection import get_write_connection
from photomanager.data.event_repository import EventRepository
from photomanager.data.folder_repository import FolderRepository
from photomanager.data.photo_repository import PhotoRepository
from photomanager.data.source_repository import SourceRepository
from photomanager.data.tag_repository import TagRepository
from photomanager.domain.entities import Photo
from photomanager.domain.enums import PhotoStatus, TagSource
from photomanager.domain.events import Event
from photomanager.domain.names import date_from_name
from photomanager.indexing.events import find_events, name_from_folder
from photomanager.services import events as events_svc
from photomanager.services import sources

PUNE, GOA = (18.52, 73.85, "Pune, IN"), (15.55, 73.75, "Calangute, IN")


class Album:
    def __init__(self, tmp: Path) -> None:
        self.settings = Settings(data_dir=tmp / "mac")
        sources.open_library(self.settings)
        self.conn = get_write_connection(self.settings.db_path)
        self.photos, self.tags, self.events = (r(self.conn) for r in (PhotoRepository, TagRepository, EventRepository))
        self.source = SourceRepository(self.conn).add(tmp / "Photos", "Photos")
        self.n = 0
        for day in range(0, 360, 12):  # ordinary days at home
            self.shoot(datetime(2023, 1, 1, 18) + timedelta(days=day), 2, PUNE)

    def shoot(self, start: datetime, n: int, place=None, folder: str = "", tag: str = "") -> list[int]:  # type: ignore[no-untyped-def]
        ids = []
        for i in range(n):
            self.n += 1
            name = f"{self.n}.jpg"
            lat, lon, where = place or (None, None, None)
            photo_id = self.photos.upsert(
                Photo(
                    0, f"h{self.n}", self.source.path / folder / name, name, 1, 1, PhotoStatus.INDEXED,
                    taken_at=(start + timedelta(minutes=4 * i)).replace(tzinfo=UTC), latitude=lat, longitude=lon, place=where,
                    source_id=self.source.id, thumb_path="/t.jpg",
                )
            )
            if tag:
                self.tags.add(photo_id, self.tags.get_or_create(tag).id, TagSource.AUTO)
            ids.append(photo_id)
        return ids

    def find(self) -> dict[str, Event]:
        FolderRepository(self.conn).file_photos()
        find_events(self.events)
        return {e.name: e for e in self.events.all()}


@pytest.fixture
def album(tmp_path: Path) -> Album:
    return Album(tmp_path)


def test_what_happened(album: Album) -> None:
    for day in range(3):
        album.shoot(datetime(2023, 12, 1 + day, 10), 12, GOA, tag="Beach")
    album.shoot(datetime(2023, 11, 12, 19), 15, PUNE, tag="Diwali")
    album.shoot(datetime(2023, 5, 7, 10), 10, PUNE, tag="Munj")
    album.shoot(datetime(2023, 5, 7, 20), 10, PUNE)  # dinner the same evening
    found = album.find()
    assert {n: (e.kind, e.photos, e.days) for n, e in found.items()} == {
        "Trip to Calangute": ("trip", 36, "1 to 3 December 2023"),
        "Diwali 2023": ("festival", 15, "12 November 2023"),
        "Munj in Pune": ("function", 20, "7 May 2023"),
    }


def test_a_trip_at_christmas_is_still_a_trip(album: Album) -> None:
    for day in range(3):
        album.shoot(datetime(2023, 12, 23 + day, 10), 12, GOA, tag="Christmas" if day == 1 else "Beach")
    album.shoot(datetime(2023, 5, 20, 17), 12, PUNE, "2023/Soham birthday")
    found = album.find()
    assert found["Trip to Calangute"].kind == "trip" and found["Soham birthday"].kind == "function"


def test_folder_names_win(album: Album) -> None:
    album.shoot(datetime(2023, 6, 3, 9), 9, PUNE, "2023/2023-06-03 Kedar lagna/DSLR", "Wedding")
    album.shoot(datetime(2023, 6, 5, 9), 9, PUNE, "2023/2023-06-03 Kedar lagna/Phone", "Wedding")
    album.shoot(datetime(2023, 8, 3, 9), 9, PUNE, "DCIM/100APPLE", "Meal")
    found = album.find()
    assert found["Kedar lagna"].photos == 18 and found["Kedar lagna"].kind == "function"
    assert "Meal, Pune" in found  # the phone named that folder, not a person


@pytest.mark.parametrize(
    ("folder", "name"),
    [
        ("2023/Goa trip/", "Goa trip"), ("2023-05-07 Soham Munj/Camera/", "Soham Munj"), ("20230507_Ratnagiri/", "Ratnagiri"),
        ("गणपती 2023/", "गणपती 2023"), ("DCIM/100CANON/", None), ("2023/2023-05/", None), ("WhatsApp Images/Sent/", None),
        ("iPhone backup/", None), ("2019/March/", None), ("", None), ("Photos/Camera Roll/", None),
    ],
)
def test_which_folders_say_what_happened(folder: str, name: str | None) -> None:
    assert name_from_folder(folder) == name


def test_a_wedding_over_several_days(album: Album) -> None:
    album.shoot(datetime(2023, 2, 10, 11), 10, PUNE, tag="Haldi")
    album.shoot(datetime(2023, 2, 11, 9), 30, PUNE, tag="Wedding")
    found = album.find()
    assert found["Wedding in Pune"].photos == 40 and len(found) == 1


def test_lamps_outside_diwali_are_not_diwali_2023(album: Album) -> None:
    album.shoot(datetime(2023, 3, 20, 19), 15, PUNE, tag="Puja")
    assert list(album.find()) == ["Puja in Pune"]


def test_names_last(album: Album) -> None:
    album.shoot(datetime(2023, 12, 1, 10), 12, GOA)
    album.shoot(datetime(2023, 12, 2, 10), 12, GOA)
    trip = album.find()["Trip to Calangute"]
    events_svc.rename(trip.id, "  Goa with Aaji ", album.settings)
    album.shoot(datetime(2023, 12, 2, 20), 5, GOA)
    album.shoot(datetime(2023, 4, 1, 10), 12, PUNE)
    found = album.find()
    assert found["Goa with Aaji"].id == trip.id and found["Goa with Aaji"].photos == 29
    events_svc.rename(trip.id, "", album.settings)
    assert "Trip to Calangute" in album.find()


def test_joining_and_hiding(album: Album) -> None:
    album.shoot(datetime(2023, 4, 1, 10), 12, PUNE, tag="Puja")
    album.shoot(datetime(2023, 4, 4, 10), 12, PUNE)
    first, second = sorted(album.find().values(), key=lambda e: e.starts)
    events_svc.join(first, second, album.settings)
    [both] = album.find().values()
    assert both.photos == 24
    events_svc.set_hidden(both.id, True, album.settings)
    assert album.find() == {} and [e.id for e in events_svc.all_events(album.settings, hidden=True)] == [both.id]


def test_too_few_photos_are_everyday_life(album: Album) -> None:
    album.shoot(datetime(2023, 4, 1, 10), 7, PUNE)
    assert album.find() == {}


@pytest.mark.parametrize(
    ("name", "taken"),
    [
        ("IMG-20231112-WA0007.jpg", datetime(2023, 11, 12, 12)), ("WhatsApp Image 2023-11-12 at 18.05.09.jpeg", datetime(2023, 11, 12, 18, 5, 9)),
        ("20240325_101502.jpg", datetime(2024, 3, 25, 10, 15, 2)), ("Screenshot_20240102-093011.png", datetime(2024, 1, 2, 9, 30, 11)),
        ("IMG_1234.JPG", None), ("DSC_20231399.jpg", None), ("IMG-20230231-WA0001.jpg", None), ("9820231112345.jpg", None),
    ],
)
def test_dates_in_file_names(name: str, taken: datetime | None) -> None:
    assert date_from_name(name) == (taken.replace(tzinfo=UTC) if taken else None)
