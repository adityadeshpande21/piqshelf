from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Protocol, runtime_checkable

from PIL import Image

from photomanager.domain.faces import FoundFace


@runtime_checkable
class TaggerProvider(Protocol):
    def tag(self, image_path: Path) -> list[str]: ...


@runtime_checkable
class EmbedderProvider(Protocol):
    def warm_up(self) -> None:
        """Load the model now (blocking). Raises if embeddings are unavailable
        on this machine -- callers use that to mark semantic search unavailable."""
        ...

    def embed_image(self, image_path: Path) -> bytes: ...
    def embed_text(self, query: str) -> bytes: ...


@runtime_checkable
class FaceProvider(Protocol):
    def is_ready(self) -> bool:
        """True once the face models are on this Mac."""
        ...

    def fetch(self, on_progress: Callable[[int, int], None] = ...) -> None:
        """One-time download of the face models. Raises with a readable message."""
        ...

    def find(self, image: Image.Image) -> list[FoundFace]: ...
