from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

from photomanager.domain.entities import Source


@dataclass
class Settings:
    data_dir: Path | None = None  # None -> the usual place in the user's Library folder
    thumb_size: tuple[int, int] = field(default_factory=lambda: (256, 256))
    dark_mode: bool | None = None  # None follows the system's light/dark preference
    find_people: bool = False  # the user agreed to look for faces
    find_things: bool = False  # the user wants tags and search by description
    last_place: str = ""  # the page that was open when the app was closed
    row_height: int = 200  # how large photos are shown
    legacy_source: Path | None = None  # the one folder of an older version, until it is moved in
    models_dir_override: Path | None = None  # None -> default app_data_dir/models

    @property
    def app_data_dir(self) -> Path:
        """Everything that can't be recreated lives here, on the Mac: one library for all photo
        folders and drives."""
        return self.data_dir or Path.home() / "Library" / "Application Support" / "PiqShelf"

    @property
    def outbox_dir(self) -> Path:
        return Path.home() / "Library" / "Caches" / "PiqShelf" / "Sharing"

    @property
    def config_file(self) -> Path:
        return self.app_data_dir / "config.json"

    @property
    def db_path(self) -> Path:
        return self.app_data_dir / "library.db"

    @property
    def faces_dir(self) -> Path:
        return self.app_data_dir / "faces"

    @property
    def prints_dir(self) -> Path:
        return self.app_data_dir / "prints"

    @property
    def thumbs_dir(self) -> Path:
        return self.app_data_dir / "thumbs"

    def thumbs_for(self, source: Source | None) -> Path:
        """Thumbnails stay beside the photos: a million of them take about 40 GB. Only for a
        drive that can't be written to are they kept on the Mac."""
        if source is None or source.thumbs_on_mac:
            return self.thumbs_dir
        return source.path / ".piqshelf" / "thumbs"

    @property
    def models_dir(self) -> Path:
        # AI models belong to the app (one copy per machine), NOT to the photo
        # library -- switching photo folders must not re-download the model, and
        # it must be loadable before any source is configured at all. Defaults to
        # app_data_dir/models but can be pointed elsewhere (models_dir_override),
        # e.g. an external drive or a folder the model was pre-downloaded into.
        return self.models_dir_override or (self.app_data_dir / "models")

    def save(self) -> None:
        self.app_data_dir.mkdir(parents=True, exist_ok=True)
        data: dict[str, str | bool | int | None] = {
            "source_path": str(self.legacy_source) if self.legacy_source else None,
            "dark_mode": self.dark_mode,
            "find_people": self.find_people,
            "find_things": self.find_things,
            "last_place": self.last_place,
            "row_height": self.row_height,
            "models_dir_override": str(self.models_dir_override)
            if self.models_dir_override
            else None,
        }
        self.config_file.write_text(json.dumps(data))

    @classmethod
    def load(cls) -> Settings:
        settings = cls()
        config_file = settings.config_file
        if config_file.exists():
            try:
                data = json.loads(config_file.read_text())
                if data.get("source_path"):
                    settings.legacy_source = Path(data["source_path"])
                if "dark_mode" in data:
                    settings.dark_mode = data["dark_mode"]
                settings.find_people = bool(data.get("find_people"))
                settings.find_things = bool(data.get("find_things"))
                settings.last_place = str(data.get("last_place") or "")
                settings.row_height = int(data.get("row_height") or 200)
                if data.get("models_dir_override"):
                    settings.models_dir_override = Path(data["models_dir_override"])
            except (ValueError, KeyError, TypeError):
                pass
        return settings
