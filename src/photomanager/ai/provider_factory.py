from __future__ import annotations

from photomanager.ai.null_provider import NullEmbedder, NullTagger
from photomanager.ai.protocols import EmbedderProvider, FaceProvider, TaggerProvider
from photomanager.config.settings import Settings


def select_tagger() -> TaggerProvider:
    """Single capability-detection point for auto-tagging. Rest of the app never
    branches on platform -- it just gets a TaggerProvider back."""
    try:
        from photomanager.ai.vision_provider import VisionTagger

        return VisionTagger()
    except Exception:
        # Not macOS, pyobjc/Vision missing, or unsupported OS version -- fall
        # back rather than crash startup (AD-5: app runs anywhere).
        return NullTagger()


def select_embedder(settings: Settings) -> EmbedderProvider:
    """Single capability-detection point for semantic-search embeddings."""
    try:
        from photomanager.ai.mlx_provider import MLXEmbedder

        settings.models_dir.mkdir(parents=True, exist_ok=True)
        return MLXEmbedder(settings.models_dir)
    except Exception:
        # Not Apple Silicon, mlx/mlx-embeddings missing, or init failure.
        return NullEmbedder()


def select_face_finder(settings: Settings) -> FaceProvider:
    """Works on any platform; the models are downloaded only when the user asks for people."""
    from photomanager.ai.face_provider import FaceFinder

    return FaceFinder(settings.models_dir)
