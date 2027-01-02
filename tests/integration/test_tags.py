"""Tags the app adds by itself, the questions about doubtful ones, and describing photos."""

from datetime import date
from pathlib import Path

import numpy as np
import pytest
from test_people import NOBODY, photo
from test_work import Home

from photomanager.data.tag_repository import TagRepository
from photomanager.domain.enums import TagSource
from photomanager.domain.festivals import festival_on
from photomanager.domain.tag_catalog import CATALOG, GROUPS
from photomanager.indexing import face_grouping
from photomanager.indexing.look_pipeline import _Rules
from photomanager.search.filters import FilterSet
from photomanager.services import tags as tags_svc

RED, BLUE, PINK = (200, 0, 0), (0, 0, 200), (200, 40, 60)


@pytest.fixture
def home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Home:
    monkeypatch.setattr(face_grouping, "looks_young", lambda v: np.zeros(len(v), bool))
    made = Home(tmp_path)
    for p in made.family.rglob("*.jpg"):
        p.unlink()
    for name, color in (("red", RED), ("blue", BLUE), ("pink", PINK), ("black", (0, 0, 0))):
        photo(made.family / f"{name}.jpg", color, color)
    made.settings.find_things = True
    return made


def tagged(home: Home, name: str) -> set[str]:
    return {home.photos.get(i).filename for i in home.views.ids(home.views.show(FilterSet(tags=[name])))}  # type: ignore[union-attr]


def test_a_tag_of_ones_own_is_found_by_its_description(home: Home) -> None:
    tags = TagRepository(home.conn)
    red = tags_svc.add_own("Our gate", "a red gate", home.conn)
    assert red is not None and red.looked_for
    tags.set_cutoff(red.id, 0.5)
    home.work.tags_changed()
    home.scan(home.add(home.family))
    assert home.model.looked == 4 and "red.jpg" in tagged(home, "Our gate") and "blue.jpg" not in tagged(home, "Our gate")
    photo_id = next(iter(home.views.ids(home.views.show(FilterSet(tags=["our gate"])))))
    assert tags.source_for(photo_id, red.id) is TagSource.AUTO

    # no is never overruled, also not when everything is worked out again
    for i in home.views.ids(home.views.show(FilterSet(tags=["Our gate"]))):
        tags_svc.answer(red.id, i, False, tags)
    home.work.tags_changed()
    home.runner.join()
    assert tagged(home, "Our gate") == set() and home.model.looked == 4


def test_switching_a_tag_off_keeps_what_the_user_did(home: Home) -> None:
    tags = TagRepository(home.conn)
    red = tags_svc.add_own("Red", "something red", home.conn)
    assert red is not None
    tags.set_cutoff(red.id, 0.5)
    home.scan(home.add(home.family))
    black = next(i for i in home.views.ids(home.views.show(FilterSet())) if home.photos.get(i).filename == "black.jpg")  # type: ignore[union-attr]
    tags_svc.apply([black], ["red"], [], tags)
    assert "black.jpg" in tagged(home, "Red") and len(tagged(home, "Red")) > 1
    tags.set_looked_for(red.id, False)
    home.work.tags_changed()
    home.runner.join()
    assert tagged(home, "Red") == {"black.jpg"}


def test_close_calls_are_asked_about(home: Home) -> None:
    tags = TagRepository(home.conn)
    red = tags_svc.add_own("Red", "something red", home.conn)
    assert red is not None
    home.scan(home.add(home.family))
    scores = {
        home.photos.get(r[0]).filename: r[1]  # type: ignore[union-attr]
        for r in home.conn.execute("SELECT photo_id, score FROM photo_tag WHERE tag_id = ?", (red.id,))
    }
    between = tags.get(red.id).cutoff + scores["red.jpg"] + 0.01  # type: ignore[union-attr, operator]
    tags.set_cutoff(red.id, between)
    home.work.tags_changed()
    home.runner.join()
    [ask] = [i for i in tags.maybe(red.id, 10) if home.photos.get(i).filename == "red.jpg"]  # type: ignore[union-attr]
    assert "red.jpg" not in tagged(home, "Red")
    tags_svc.answer(red.id, ask, True, tags)
    assert "red.jpg" in tagged(home, "Red") and ask not in tags.maybe(red.id, 10)


def test_describing_a_photo(home: Home) -> None:
    home.scan(home.add(home.family))
    view = home.views.show(FilterSet(semantic_query="blue"))
    assert home.photos.get(home.views.ids(view)[0]).filename == "blue.jpg"  # type: ignore[union-attr]
    photo(home.family / "sky.jpg", (0, 0, 190), (0, 0, 190))
    home.scan(home.sources.all()[0])
    found = [home.photos.get(i).filename for i in home.views.ids(home.views.show(FilterSet(semantic_query="blue")))]  # type: ignore[union-attr]
    assert set(found[:2]) == {"blue.jpg", "sky.jpg"}
    only = home.views.show(FilterSet(semantic_query="blue", words="sky"))
    assert only.total == 1


def test_festivals_count_in_their_season(home: Home) -> None:
    """Diwali moves through October and November, and lamps in March are not Diwali."""
    assert festival_on(date(2023, 11, 12)) == festival_on(date(2024, 10, 31)) == "Diwali"
    assert festival_on(date(2023, 9, 19)) == festival_on(date(2023, 9, 28)) == "Ganeshotsav"
    assert festival_on(date(2024, 3, 25)) == "Holi" and festival_on(date(2023, 3, 25)) is None
    assert festival_on(date(2024, 12, 25)) == "Christmas" and festival_on(date(1990, 11, 1)) is None

    tags = [t for t in TagRepository(home.conn).looked_for() if t.name in ("Diwali", "Rangoli")]
    rules = _Rules(tags, home.model)
    photos = np.eye(1, 768, dtype=np.float32).repeat(3, 0)
    score = rules.score(photos, [date(2023, 11, 12), date(2023, 3, 1), None])
    diwali, rangoli = (next(n for n, t in enumerate(tags) if t.name == name) for name in ("Diwali", "Rangoli"))
    assert score[0, diwali] > score[2, diwali] > score[1, diwali]
    assert score[0, rangoli] == score[1, rangoli]


def test_the_list_of_tags() -> None:
    names = [c.name for c in CATALOG]
    assert len(set(names)) == len(names) and all(c.group in GROUPS and c.phrases and c.marathi for c in CATALOG)
    assert all(other in names for c in CATALOG for other in c.unlike)
    assert all(NOBODY)  # keeps the shared colours in use


def test_switched_off_tags_stay_off(home: Home) -> None:
    tags = TagRepository(home.conn)
    dog = tags.find("कुत्रा")
    assert dog is not None and dog.name == "Dog"
    tags.set_looked_for(dog.id, False)
    from photomanager.services import sources

    sources.open_library(home.settings)
    assert not tags.get(dog.id).looked_for  # type: ignore[union-attr]


def test_a_new_version_improves_tags_but_not_the_users_choices(home: Home) -> None:
    from photomanager.services import sources

    tags = TagRepository(home.conn)
    dog, beach = tags.find("Dog"), tags.find("Beach")
    assert dog is not None and beach is not None and dog.cutoff is not None
    tags.define("Dog", ["an older description"], dog.other_name, dog.grouping, False, dog.cutoff + 0.04)
    tags_svc.set_level(beach.id, "fewer", home.conn)
    strict, version = tags.get(beach.id).cutoff, tags_svc.version(home.conn)  # type: ignore[union-attr]
    sources.open_library(home.settings)
    now = tags.get(dog.id)
    assert now is not None and now.phrases == dog.phrases and now.cutoff == dog.cutoff and not now.looked_for
    assert tags.get(beach.id).cutoff == strict  # type: ignore[union-attr]
    assert tags_svc.version(home.conn) == version + 1
    sources.open_library(home.settings)
    assert tags_svc.version(home.conn) == version + 1


def test_level(home: Home) -> None:
    tags = TagRepository(home.conn)
    beach = tags.find("Beach")
    assert beach is not None and tags_svc.level_of(beach) == "normal"
    for level in ("fewer", "more", "normal"):
        tags_svc.set_level(beach.id, level, home.conn)
        assert tags_svc.level_of(tags.get(beach.id)) == level  # type: ignore[arg-type]
