from __future__ import annotations

from pathlib import Path

import numpy as np

MODEL_NAME = "mlx-community/siglip-so400m-patch14-384"


class MLXEmbedder:
    """EmbedderProvider backed by mlx-embeddings' SigLIP dual encoder (Apple Silicon only).

    Byte contract (shared with search/semantic.py): numpy.float32, L2-normalized
    before serialization, via .tobytes(). Normalizing at write time means
    search-time similarity is a plain dot product -- no per-query re-normalization
    of the whole matrix. The vector dimension is whatever SigLIP so400m produces
    (not assumed/hardcoded anywhere) -- search/semantic.py infers it from the
    stored blob length.

    Model + processor load lazily on first embed_* call so provider_factory's
    capability probe (constructing this class) stays fast; the mlx-embeddings
    import and model download only happen once real work is requested.
    """

    def __init__(self, models_dir: Path) -> None:
        self._models_dir = models_dir
        self._model = None
        self._processor = None

    def _ensure_loaded(self) -> None:
        if self._model is not None:
            return
        from mlx_embeddings import load

        self._model, self._processor = load(MODEL_NAME)

    def embed_image(self, image_path: Path) -> bytes:
        import mlx.core as mx
        from PIL import Image

        self._ensure_loaded()
        assert self._model is not None and self._processor is not None

        image = Image.open(image_path).convert("RGB")
        inputs = self._processor(images=image, padding="max_length", return_tensors="np")
        pixel_values = mx.array(inputs.pixel_values).transpose(0, 2, 3, 1).astype(mx.float32)
        outputs = self._model(pixel_values=pixel_values)
        vec = np.asarray(outputs.image_embeds[0], dtype=np.float32)
        return _l2_normalize(vec).tobytes()

    def embed_text(self, query: str) -> bytes:
        import mlx.core as mx

        self._ensure_loaded()
        assert self._model is not None and self._processor is not None

        inputs = self._processor(text=[query], padding="max_length", return_tensors="np")
        input_ids = mx.array(inputs.input_ids)
        outputs = self._model(input_ids=input_ids)
        vec = np.asarray(outputs.text_embeds[0], dtype=np.float32)
        return _l2_normalize(vec).tobytes()


def _l2_normalize(vec: np.ndarray) -> np.ndarray:
    norm = np.linalg.norm(vec)
    return vec / norm if norm > 0 else vec
