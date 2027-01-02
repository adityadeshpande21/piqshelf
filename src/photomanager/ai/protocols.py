from __future__ import annotations

from collections.abc import Callable, Sequence
from typing import Protocol, runtime_checkable

import numpy as np
from numpy.typing import NDArray
from PIL import Image

from photomanager.domain.faces import FoundFace

Vectors = NDArray[np.float32]


@runtime_checkable
class PictureProvider(Protocol):
    """Turns pictures and words into numbers that are close together when the words describe
    the picture."""

    def is_ready(self) -> bool:
        """True once the model is on this Mac."""
        ...

    def fetch(self, on_progress: Callable[[int, int], None] = ...) -> None:
        """One-time download of the model. Raises with a readable message."""
        ...

    def pictures(self, images: Sequence[Image.Image]) -> Vectors: ...

    def words(self, texts: Sequence[str]) -> Vectors: ...


@runtime_checkable
class FaceProvider(Protocol):
    def is_ready(self) -> bool:
        """True once the face models are on this Mac."""
        ...

    def fetch(self, on_progress: Callable[[int, int], None] = ...) -> None:
        """One-time download of the face models. Raises with a readable message."""
        ...

    def find(self, image: Image.Image) -> list[FoundFace]: ...
