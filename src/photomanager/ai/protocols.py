from pathlib import Path
from typing import Protocol, runtime_checkable


@runtime_checkable
class TaggerProvider(Protocol):
    def tag(self, image_path: Path) -> list[str]: ...


@runtime_checkable
class EmbedderProvider(Protocol):
    def embed_image(self, image_path: Path) -> bytes: ...
    def embed_text(self, query: str) -> bytes: ...
