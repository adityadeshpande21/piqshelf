from __future__ import annotations

from photomanager.config.settings import Settings


class SourceMonitor:
    """Is the photo drive plugged in? The UI asks every few seconds."""

    def __init__(self, settings: Settings) -> None:
        self._settings = settings

    def is_connected(self) -> bool:
        source = self._settings.source_path
        if source is None:
            return False
        try:
            return source.is_dir()
        except OSError:
            return False
