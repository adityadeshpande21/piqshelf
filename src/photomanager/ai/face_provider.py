"""Finds faces and turns each into 128 numbers that are close together for the same person.

Apple's Vision finds faces but has no public way to tell who someone is, so this uses two
small open models instead: YuNet (MIT) finds faces, SFace (Apache 2.0) describes them.
"""

from __future__ import annotations

import hashlib
import os
import threading
from collections.abc import Callable
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image

from photomanager.domain.faces import FoundFace

SIDE = 1024
_HOST = "https://huggingface.co/opencv"
MODELS = {
    "yunet.onnx": (
        f"{_HOST}/face_detection_yunet/resolve/3cc26e7f1014a5ee5d74a42acee58bafc9d0a310/"
        "face_detection_yunet_2023mar.onnx",
        "8f2383e4dd3cfbb4553ea8718107fc0423210dc964f9f4280604804ed2552fa4",
    ),
    "sface.onnx": (
        f"{_HOST}/face_recognition_sface/resolve/3d7082438a6e4551e840c9b2bb60b71e8da4b524/"
        "face_recognition_sface_2021dec.onnx",
        "0ba9fbfa01b5270c96627c4ef784da859931e02f04419c829e83484087c34e79",
    ),
}
# Where the eyes, nose and mouth corners belong in the 112 x 112 picture SFace expects.
_PLACES = np.array(
    [[38.2946, 51.6963], [73.5318, 51.5014], [56.0252, 71.7366], [41.5493, 92.3655], [70.7299, 92.2041]]
)


class FaceModelError(Exception):
    pass


class FaceFinder:
    """FaceProvider for any platform. Safe to call from several threads: each gets its own
    copy of the models."""

    def __init__(self, models_dir: Path) -> None:
        self._dir = models_dir / "faces"
        self._local = threading.local()

    def is_ready(self) -> bool:
        return all((self._dir / name).is_file() for name in MODELS)

    def fetch(self, on_progress: Callable[[int, int], None] = lambda *_: None) -> None:
        """Downloads the two models once (39 MB). Nothing else ever uses the network."""
        import httpx

        self._dir.mkdir(parents=True, exist_ok=True)
        done, total = 0, 38_928_942
        for name, (url, checksum) in MODELS.items():
            target = self._dir / name
            if target.is_file():
                continue
            part = target.with_suffix(".part")
            digest = hashlib.sha256()
            try:
                with (
                    httpx.stream("GET", url, follow_redirects=True, timeout=30) as response,
                    part.open("wb") as out,
                ):
                    response.raise_for_status()
                    for block in response.iter_bytes(1 << 18):
                        out.write(block)
                        digest.update(block)
                        done += len(block)
                        on_progress(done, total)
            except httpx.HTTPError as exc:
                part.unlink(missing_ok=True)
                raise FaceModelError(
                    "The face models couldn't be downloaded. Check your internet connection and try again."
                ) from exc
            if digest.hexdigest() != checksum:
                part.unlink(missing_ok=True)
                raise FaceModelError("The downloaded face model was damaged. Please try again.")
            part.replace(target)

    def _tools(self) -> tuple[Any, Any]:
        tools = getattr(self._local, "tools", None)
        if tools is None:
            os.environ.setdefault("OPENCV_LOG_LEVEL", "ERROR")  # hides harmless warnings
            import cv2

            cv2.utils.logging.setLogLevel(cv2.utils.logging.LOG_LEVEL_ERROR)
            cv2.setNumThreads(1)  # several photos are looked at side by side already
            tools = (
                cv2.FaceDetectorYN.create(str(self._dir / "yunet.onnx"), "", (320, 320), 0.6, 0.3, 5000),
                cv2.FaceRecognizerSF.create(str(self._dir / "sface.onnx"), ""),
            )
            self._local.tools = tools
        return tools

    def find(self, image: Image.Image) -> list[FoundFace]:
        """Every face in an upright photo."""
        import cv2

        detector, recogniser = self._tools()
        small = image.copy()
        small.thumbnail((SIDE, SIDE), Image.Resampling.BILINEAR)
        pixels = np.asarray(small.convert("RGB"))[:, :, ::-1].copy()
        height, width = pixels.shape[:2]
        if min(height, width) < 32:
            return []

        found: list[Any] = []
        for side in (SIDE, 256):  # the second, much smaller look catches close-ups that fill the photo
            k = min(1.0, side / max(height, width))
            if side == 256 and k == 1:
                continue
            view = pixels
            if k < 1:
                size = (max(32, round(width * k)), max(32, round(height * k)))
                view = cv2.resize(pixels, size, interpolation=cv2.INTER_AREA)
            detector.setInputSize((view.shape[1], view.shape[0]))
            rows = detector.detect(view)[1]
            for row in rows if rows is not None else []:
                row = np.concatenate([row[:14] / k, row[14:]])
                if row[2] < 12 or row[3] < 12:
                    continue
                twin = next((n for n, other in enumerate(found) if _same_spot(other, row)), None)
                if twin is None:
                    found.append(row)
                elif row[14] > found[twin][14]:
                    found[twin] = row

        faces = []
        for row in found:
            points = row[4:14].reshape(5, 2)
            vector = recogniser.feature(_straighten(pixels, points))[0]
            length = np.linalg.norm(vector)
            if not np.isfinite(length) or length == 0:
                continue
            faces.append(
                FoundFace(
                    x=float(row[0] / width),
                    y=float(row[1] / height),
                    w=float(row[2] / width),
                    h=float(row[3] / height),
                    score=float(row[14]),
                    px=float(row[2]),
                    turn=_turn(points),
                    vector=(vector / length).astype(np.float16).tobytes(),
                )
            )
        return faces


def _same_spot(a: Any, b: Any) -> bool:
    return bool(
        abs(a[0] + a[2] / 2 - b[0] - b[2] / 2) < max(a[2], b[2]) * 0.5
        and abs(a[1] + a[3] / 2 - b[1] - b[3] / 2) < max(a[3], b[3]) * 0.5
    )


def _turn(points: Any) -> float:
    """How far the head is turned, from where the nose sits between the eyes."""
    eyes = points[1] - points[0]
    apart = np.linalg.norm(eyes) + 1e-6
    return float(abs((points[2] - (points[0] + points[1]) / 2) @ (eyes / apart)) / apart)


def _straighten(picture: Any, points: Any) -> Any:
    import cv2

    rows, to = [], []
    for (x, y), (u, v) in zip(points, _PLACES, strict=True):
        rows += [[x, -y, 1, 0], [y, x, 0, 1]]
        to += [u, v]
    a, b, dx, dy = np.linalg.lstsq(np.array(rows), np.array(to), rcond=None)[0]
    how = cv2.INTER_AREA if a * a + b * b < 1 else cv2.INTER_CUBIC
    return cv2.warpAffine(picture, np.array([[a, -b, dx], [b, a, dy]]), (112, 112), flags=how)
