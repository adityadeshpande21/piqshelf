import json
from pathlib import Path

from photomanager.config.settings import Settings
from photomanager.domain.entities import Source


def test_one_library_on_the_mac(tmp_path: Path, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    s = Settings()
    support = tmp_path / "Library" / "Application Support" / "PiqShelf"
    assert s.db_path == support / "library.db"
    assert s.faces_dir.parent == s.prints_dir.parent == support


def test_thumbnails_stay_beside_the_photos(tmp_path: Path) -> None:
    s = Settings(data_dir=tmp_path / "mac")
    drive = Source(id=1, path=tmp_path / "drive", label="drive")
    assert s.thumbs_for(drive) == tmp_path / "drive" / ".piqshelf" / "thumbs"
    drive.thumbs_on_mac = True
    assert s.thumbs_for(drive) == tmp_path / "mac" / "thumbs"


def test_settings_save_and_load(tmp_path: Path, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    Settings(dark_mode=True, find_people=True).save()
    loaded = Settings.load()
    assert loaded.dark_mode is True and loaded.find_people and loaded.legacy_source is None


def test_folder_from_an_older_version(tmp_path: Path, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    config = Settings().config_file
    config.parent.mkdir(parents=True)
    config.write_text(json.dumps({"source_path": "/Volumes/Photos/Family"}))
    assert Settings.load().legacy_source == Path("/Volumes/Photos/Family")
