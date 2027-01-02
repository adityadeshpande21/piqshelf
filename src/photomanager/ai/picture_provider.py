"""Tells what a picture shows, with SigLIP 2 (Google, Apache 2.0).

One model does both jobs: it finds photos that fit a description, in English, Marathi and
many other languages, and it decides which tags fit a photo. It runs on any computer, so
what is tested is what people get.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import threading
import time
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image

from photomanager.ai.download import ModelFile, fetch
from photomanager.ai.protocols import Vectors

_SIDE, _WORDS = 256, 64
_HOST = (
    "https://huggingface.co/onnx-community/siglip2-base-patch16-256-ONNX/resolve/"
    "d1114256522a37ffa257a0a58017348ab0058db2"
)
PICTURES, TEXTS, TOKENS = "pictures.onnx", "words.onnx", "tokenizer.json"
MODELS = (
    ModelFile(
        PICTURES, f"{_HOST}/onnx/vision_model_fp16.onnx", 186_131_676,
        "fe9ad8020a6d3d98d394c9be8f07064066135fc2f87ec11692de0b677c0ac4db",
    ),
    ModelFile(
        # The smaller versions of this file drift by a few percent, which ruins the tags.
        TEXTS, f"{_HOST}/onnx/text_model_fp16.onnx", 564_862_230,
        "80954edffdc689599e5d5bc6a1738380bc9e8139a18e5c8892485f248b6b4890",
    ),
    ModelFile(
        TOKENS, f"{_HOST}/tokenizer.json", 34_363_039,
        "cb9140fae3ac5122c972d37adf83e1248471a38147ad76f8215c8872c6fd8322",
    ),
)
_CHOICE, _PHRASES = "fastest.json", "phrases.npz"


def _session(path: Path, apple: bool = False) -> Any:
    import onnxruntime as ort

    options = ort.SessionOptions()
    options.log_severity_level = 3
    # Leave two cores for the window and the rest of the Mac.
    options.intra_op_num_threads = max(2, (os.cpu_count() or 2) - 2)
    if not apple:
        return ort.InferenceSession(os.fspath(path), options, providers=["CPUExecutionProvider"])
    for name, size in (("batch_size", 1), ("num_channels", 3), ("height", _SIDE), ("width", _SIDE)):
        options.add_free_dimension_override_by_name(name, size)
    cache = path.parent / "apple"
    cache.mkdir(exist_ok=True)
    return ort.InferenceSession(
        os.fspath(path),
        options,
        providers=[
            ("CoreMLExecutionProvider", {"ModelFormat": "MLProgram", "ModelCacheDirectory": os.fspath(cache)}),
            "CPUExecutionProvider",
        ],
    )


def _pixels(image: Image.Image) -> Vectors:
    small = image.convert("RGB").resize((_SIDE, _SIDE), Image.Resampling.BILINEAR)
    return (np.asarray(small, np.float32) / 127.5 - 1).transpose(2, 0, 1)


def _unit(vectors: Any) -> Vectors:
    found = np.asarray(vectors, np.float32)
    return np.asarray(found / np.maximum(np.linalg.norm(found, axis=1, keepdims=True), 1e-6), np.float32)


class PictureModel:
    """PictureProvider for any platform."""

    def __init__(self, models_dir: Path) -> None:
        self._dir = models_dir / "pictures"
        self._lock = threading.Lock()
        self._pictures: Any = None
        self._texts: Any = None
        self._tokens: Any = None
        self._one_by_one = False
        self._known: dict[str, Any] | None = None

    def is_ready(self) -> bool:
        return all((self._dir / m.name).is_file() for m in MODELS)

    def fetch(self, on_progress: Callable[[int, int], None] = lambda *_: None) -> None:
        fetch(MODELS, self._dir, on_progress, "The picture model")

    def pictures(self, images: Sequence[Image.Image]) -> Vectors:
        with self._lock:
            if self._pictures is None:
                self._one_by_one = _apple_is_faster(self._dir)
                self._pictures = _session(self._dir / PICTURES, apple=self._one_by_one)
        pixels = np.stack([_pixels(i) for i in images])
        step = 1 if self._one_by_one else 8
        return _unit(
            np.concatenate(
                [
                    self._pictures.run(["pooler_output"], {"pixel_values": pixels[i : i + step]})[0]
                    for i in range(0, len(pixels), step)
                ]
            )
        )

    def words(self, texts: Sequence[str]) -> Vectors:
        """The phrases of the tags are asked for again and again, so what was worked out once is
        kept beside the model."""
        with self._lock:
            known = self._phrases()
            fresh = [t for t in dict.fromkeys(texts) if t not in known]
            if fresh:
                known |= dict(zip(fresh, self._read(fresh), strict=True))
                if len(fresh) > 4:  # not what the user happens to search for
                    self._keep(known)
            return np.stack([known[t] for t in texts])

    def _read(self, texts: list[str]) -> Vectors:
        if self._texts is None:
            from tokenizers import Tokenizer

            self._tokens = Tokenizer.from_file(os.fspath(self._dir / TOKENS))
            self._tokens.enable_truncation(_WORDS)
            self._tokens.enable_padding(length=_WORDS, pad_id=0, pad_token="<pad>")
            self._texts = _session(self._dir / TEXTS)
        return _unit(
            np.concatenate(
                [
                    self._texts.run(
                        ["pooler_output"],
                        {"input_ids": np.array([self._tokens.encode(t.lower()).ids], np.int64)},
                    )[0]
                    for t in texts
                ]
            )
        )

    def _phrases(self) -> dict[str, Any]:
        if self._known is None:
            try:
                with np.load(self._dir / _PHRASES) as kept:
                    self._known = dict(zip(kept["texts"].tolist(), kept["vectors"], strict=True))
            except (OSError, ValueError, KeyError):
                self._known = {}
        return self._known

    def _keep(self, known: dict[str, Any]) -> None:
        part = self._dir / "phrases.part.npz"
        np.savez(part, texts=np.array(list(known)), vectors=np.stack(list(known.values())))
        part.replace(self._dir / _PHRASES)


def _apple_is_faster(folder: Path) -> bool:
    """Apple's own engine is usually several times faster than plain processor cores, but not on
    every Mac and macOS version. So it is tried once, in a separate process that may fail, and
    used only if it is quicker and sees the same things."""
    if sys.platform != "darwin":
        return False
    import platform

    here = platform.mac_ver()[0]
    choice = folder / _CHOICE
    try:
        known = json.loads(choice.read_text())
        if known["macos"] == here:
            return bool(known["apple"])
    except (OSError, ValueError, KeyError):
        pass
    try:
        done = subprocess.run(
            [sys.executable, "-m", "photomanager.ai.picture_provider", os.fspath(folder / PICTURES)],
            capture_output=True, text=True, timeout=300, check=True,
        )
        apple = done.stdout.strip().endswith("apple")
    except (subprocess.SubprocessError, OSError):
        apple = False
    choice.write_text(json.dumps({"macos": here, "apple": apple}))
    return apple


def _try_both(path: Path) -> bool:
    noise = np.random.default_rng(7)
    shapes = [
        Image.fromarray(noise.integers(0, 255, (n, n, 3), np.uint8)).resize((_SIDE, _SIDE)) for n in (3, 5, 9, 17)
    ]
    found, seconds = [], []
    for apple in (False, True):
        session = _session(path, apple)
        inputs = [{"pixel_values": _pixels(s)[None]} for s in shapes]
        session.run(["pooler_output"], inputs[0])  # the first run also sets things up
        start = time.perf_counter()
        found.append(_unit(np.concatenate([session.run(["pooler_output"], i)[0] for i in inputs])))
        seconds.append(time.perf_counter() - start)
    return bool((found[0] * found[1]).sum(1).min() > 0.995 and seconds[1] < seconds[0])


if __name__ == "__main__":
    print("apple" if _try_both(Path(sys.argv[1])) else "processor")
