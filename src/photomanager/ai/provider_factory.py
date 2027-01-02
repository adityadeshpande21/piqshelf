from __future__ import annotations

from photomanager.ai.protocols import FaceProvider, PictureProvider
from photomanager.config.settings import Settings


def select_picture_model(settings: Settings) -> PictureProvider:
    """The model is downloaded only when the user asks for tags and search by description."""
    from photomanager.ai.picture_provider import PictureModel

    return PictureModel(settings.models_dir)


def select_face_finder(settings: Settings) -> FaceProvider:
    """Works on any platform; the models are downloaded only when the user asks for people."""
    from photomanager.ai.face_provider import FaceFinder

    return FaceFinder(settings.models_dir)
