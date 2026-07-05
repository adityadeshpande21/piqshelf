from __future__ import annotations

import threading
from collections.abc import Callable

from photomanager.config.settings import Settings


class SourceMonitor:
    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self._thread: threading.Thread | None = None
        self._stop_event = threading.Event()

    def is_connected(self) -> bool:
        source = self._settings.source_path
        if source is None:
            return False
        try:
            return source.exists() and source.is_dir()
        except OSError:
            return False

    def watch(
        self,
        on_lost: Callable[[], None],
        on_back: Callable[[], None],
        interval: float = 5.0,
    ) -> None:
        self._stop_event.clear()
        was_connected = self.is_connected()

        def _loop() -> None:
            nonlocal was_connected
            while not self._stop_event.wait(timeout=interval):
                now_connected = self.is_connected()
                if was_connected and not now_connected:
                    on_lost()
                elif not was_connected and now_connected:
                    on_back()
                was_connected = now_connected

        self._thread = threading.Thread(target=_loop, daemon=True, name="source-monitor")
        self._thread.start()

    def stop(self) -> None:
        self._stop_event.set()
        if self._thread:
            self._thread.join(timeout=2.0)
