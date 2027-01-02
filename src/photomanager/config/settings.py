from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class Settings:
    source_path: Path | None = None
    thumb_size: tuple[int, int] = field(default_factory=lambda: (256, 256))
    dark_mode: bool | None = None  # None follows the system's light/dark preference
    find_people: bool = False  # the user agreed to look for faces
    models_dir_override: Path | None = None  # None -> default app_data_dir/models

    @property
    def app_data_dir(self) -> Path:
        return Path.home() / "Library" / "Application Support" / "PiqShelf"

    @property
    def outbox_dir(self) -> Path:
        return Path.home() / "Library" / "Caches" / "PiqShelf" / "Sharing"

    @property
    def config_file(self) -> Path:
        return self.app_data_dir / "config.json"

    @property
    def photoindex_dir(self) -> Path:
        if self.source_path is None:
            raise ValueError("source_path is not set")
        return self.source_path / ".piqshelf"

    @property
    def db_path(self) -> Path:
        return self.photoindex_dir / "index.db"

    @property
    def thumbs_dir(self) -> Path:
        return self.photoindex_dir / "thumbs"

    @property
    def faces_dir(self) -> Path:
        return self.photoindex_dir / "faces"

    @property
    def prints_dir(self) -> Path:
        return self.photoindex_dir / "prints"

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
        data: dict[str, str | bool | None] = {
            "source_path": str(self.source_path) if self.source_path else None,
            "dark_mode": self.dark_mode,
            "find_people": self.find_people,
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
                    settings.source_path = Path(data["source_path"])
                if "dark_mode" in data:
                    settings.dark_mode = data["dark_mode"]
                settings.find_people = bool(data.get("find_people"))
                if data.get("models_dir_override"):
                    settings.models_dir_override = Path(data["models_dir_override"])
            except (json.JSONDecodeError, KeyError):
                pass
        return settings
