from __future__ import annotations

from pathlib import Path


class VisionTagger:
    """TaggerProvider backed by Apple's Vision.framework (macOS only).

    Imports pyobjc/Vision lazily in __init__ rather than at module level, so this
    module stays importable for type-checking on any platform, and the capability
    probe happens once at construction (via provider_factory's except clause)
    rather than on every photo.
    """

    def __init__(self) -> None:
        import Vision
        from Foundation import NSURL

        self._Vision = Vision
        self._NSURL = NSURL

    def tag(self, image_path: Path) -> list[str]:
        Vision = self._Vision
        url = self._NSURL.fileURLWithPath_(str(image_path))
        handler = Vision.VNImageRequestHandler.alloc().initWithURL_options_(url, {})

        tags: list[str] = []

        classify_request = Vision.VNClassifyImageRequest.alloc().init()
        face_request = Vision.VNDetectFaceRectanglesRequest.alloc().init()
        text_request = Vision.VNRecognizeTextRequest.alloc().init()

        # PyObjC converts the trailing NSError** out-param into a (success, error) tuple
        success, _error = handler.performRequests_error_(
            [classify_request, face_request, text_request], None
        )
        if not success:
            return tags

        for observation in classify_request.results() or []:
            if observation.confidence() >= 0.5:
                tags.append(str(observation.identifier()))

        if face_request.results():
            tags.append("faces")

        if text_request.results():
            tags.append("text")

        return tags
