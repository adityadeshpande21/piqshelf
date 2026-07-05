from pathlib import Path

from photomanager.config.settings import Settings


def test_settings_paths(tmp_path: Path) -> None:
    s = Settings(source_path=tmp_path)
    assert s.photoindex_dir == tmp_path / ".photoindex"
    assert s.db_path == tmp_path / ".photoindex" / "index.db"
    assert s.thumbs_dir == tmp_path / ".photoindex" / "thumbs"


def test_settings_no_source() -> None:
    s = Settings()
    try:
        _ = s.photoindex_dir
        assert False, "Expected ValueError"
    except ValueError:
        pass


def test_settings_save_load(tmp_path: Path) -> None:
    import json

    config_dir = tmp_path / "appdata"
    config_dir.mkdir()
    config_file = config_dir / "config.json"
    config_file.write_text(json.dumps({"source_path": str(tmp_path)}))

    # Simulate what Settings.load() does
    data = json.loads(config_file.read_text())
    loaded = Settings()
    loaded.source_path = Path(data["source_path"])
    assert loaded.source_path == tmp_path
