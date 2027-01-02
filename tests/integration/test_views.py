"""Pages of photos cut into months, and words turned into filters."""

from datetime import date, datetime
from pathlib import Path

import pytest
from test_events import GOA, PUNE, Album
from test_people import StubModel

from photomanager.data.folder_repository import FolderRepository
from photomanager.data.people_repository import PeopleRepository
from photomanager.search.filters import DateRange, FilterSet, Sort
from photomanager.services.views import Views


@pytest.fixture
def album(tmp_path: Path) -> Album:
    made = Album(tmp_path)
    made.conn.execute("DELETE FROM photo")
    made.shoot(datetime(2023, 11, 12, 10), 3, PUNE, "2023/Diwali", "Diwali")
    made.shoot(datetime(2023, 12, 31, 23, 50), 4, GOA, "2023/Goa trip", "Beach")  # into the new year
    made.conn.execute("UPDATE photo SET taken_at = NULL WHERE id = (SELECT MIN(id) FROM photo)")
    made.conn.commit()
    FolderRepository(made.conn).file_photos()
    return made


def test_months_and_every_place_in_them(album: Album) -> None:
    views = Views(album.settings, StubModel())
    view = views.show(FilterSet())
    assert [(s.label, s.count) for s in view.sections] == [
        ("January 2024", 1), ("December 2023", 3), ("November 2023", 2), ("No date", 1),
    ]
    ids = views.ids(view)
    rows = [r[0] for s in view.sections for r in views.rows(view, s.key, 0, 50)]
    assert rows == ids and len(set(ids)) == 7
    assert [views.at(view, n) for n in range(7)] == ids and views.at(view, 7) is None
    assert views.ids(view, 1, 4) == ids[1:5]
    old = views.show(FilterSet(sort=Sort.OLDEST))
    assert [s.key for s in old.sections] == ["2023-11", "2023-12", "2024-01", "none"]
    assert views.ids(old)[:-1] == ids[:-1][::-1]
    assert [s.count for s in views.show(FilterSet(sort=Sort.NAME)).sections] == [7]


def test_folder_and_dates(album: Album) -> None:
    views = Views(album.settings, StubModel())
    goa = FilterSet(source_id=album.source.id, folder="2023/Goa trip/")
    assert views.show(goa).total == 4
    assert views.show(FilterSet(source_id=album.source.id, folder="2023/")).total == 7
    assert views.show(FilterSet(date_range=DateRange(date(2023, 12, 31), date(2023, 12, 31)))).total == 3
    assert views.show(FilterSet(words="goa")).total == 4 and views.show(FilterSet(words="goa 100%")).total == 0


def test_one_box_understands_people_tags_places_and_years(album: Album) -> None:
    views = Views(album.settings, StubModel())
    people = PeopleRepository(album.conn)
    aaji = people.create("Aaji")
    photo_id = views.ids(views.show(FilterSet()))[0]
    album.conn.execute("INSERT INTO face(photo_id, x, y, w, h, score, px, person_id) VALUES (?, 0, 0, 1, 1, 1, 90, ?)", (photo_id, aaji))
    album.conn.commit()
    choices = views.choices()

    found, rest = views.understand("Aaji with Diwali photos in 2023 garden", choices)
    assert (found.people, found.tags, rest) == ([aaji], ["Diwali"], "garden")
    assert found.date_range == DateRange(date(2023, 1, 1), date(2023, 12, 31))
    found, rest = views.understand("समुद्रकिनारा calangute डिसेंबर २०२३", choices)
    assert (found.tags, found.place, rest) == (["Beach"], "Calangute", "")
    assert found.date_range == DateRange(date(2023, 12, 1), date(2023, 12, 31))
    assert views.show(found).total == 3
    assert views.understand("konkan", choices)[0].tags == ["Beach"]  # another word for it
    # A scene inside a description stays in it. A festival stays a filter: it goes by the date too.
    found, rest = views.understand("children running at the beach", choices)
    assert (found.tags, rest) == ([], "children running beach")
    found, rest = views.understand("children running at the beach", choices, described=False)
    assert (found.tags, rest) == (["Beach"], "children running")
    found, rest = views.understand("दिवाळी पावसात छत्री", choices)
    assert (found.tags, rest) == (["Diwali"], "पावसात छत्री")

    def kinds(text: str) -> list[tuple[str, str]]:
        return [(s.kind, s.label) for s in views.suggest(text, choices, described=False)]

    assert kinds("go")[0] == ("folder", "Goa trip") and ("words", "go") in kinds("go")
    assert ("person", "Aaji") in kinds("aa") and ("tag", "Diwali") in kinds("दिवा")
    assert ("year", "2023") in kinds("20")
