from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class Settings:
    source_path: Path | None = None
    thumb_size: tuple[int, int] = field(default_factory=lambda: (256, 256))
    dark_mode: bool | None = None  # None follows the system's light/dark preference

    @property
    def app_data_dir(self) -> Path:
        return Path.home() / "Library" / "Application Support" / "PiqShelf"

    @property
    def config_file(self) -> Path:
        return self.app_data_dir / "config.json"

    @property
    def photoindex_dir(self) -> Path:
        if self.source_path is None:
            raise ValueError("source_path is not set")
        return self.source_path / ".photoindex"

    @property
    def db_path(self) -> Path:
        return self.photoindex_dir / "index.db"

    @property
    def thumbs_dir(self) -> Path:
        return self.photoindex_dir / "thumbs"

    @property
    def models_dir(self) -> Path:
        return self.photoindex_dir / "models"

    def save(self) -> None:
        self.app_data_dir.mkdir(parents=True, exist_ok=True)
        data: dict[str, str | bool | None] = {
            "source_path": str(self.source_path) if self.source_path else None,
            "dark_mode": self.dark_mode,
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
            except (json.JSONDecodeError, KeyError):
                pass
        return settings
