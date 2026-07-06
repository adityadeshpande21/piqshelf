from __future__ import annotations

from pathlib import Path

import numpy as np

# HF repo this local folder must mirror. Also load-bearing: mlx_embeddings'
# SigLIP loader parses the patch/image size directly out of this path string via
# regex (expects it to end in "patch<N>-<size>") -- so the folder holding the
# model's files must be named exactly this, nested under whatever parent
# directory Settings points models_dir at. Never fetched over the network by
# this class -- used only for the folder name and the error message below.
MODEL_REPO = "mlx-community/siglip-so400m-patch14-384"
MODEL_DIR_NAME = "siglip-so400m-patch14-384"


class ModelNotDownloaded(Exception):
    pass


def _patch_broken_tokenizer_registration() -> None:
    """mlx_lm (a transitive dep via mlx_vlm) unconditionally calls
    AutoTokenizer.register("NewlineTokenizer", ...) at import time -- a bare
    string where current transformers requires a config class, crashing with
    AttributeError before mlx_embeddings can even be imported. That
    registration is for mlx_lm's LLM tokenizers, unused by our SigLIP
    embedding path, so it's safe to no-op when passed a non-class key.
    """
    from transformers.models.auto.tokenization_auto import AutoTokenizer

    if getattr(AutoTokenizer.register, "_piqshelf_patched", False):
        return

    original_register = AutoTokenizer.register

    def _safe_register(key: object, *args: object, **kwargs: object) -> None:
        if isinstance(key, str):
            return
        original_register(key, *args, **kwargs)

    _safe_register._piqshelf_patched = True  # type: ignore[attr-defined]
    AutoTokenizer.register = staticmethod(_safe_register)  # type: ignore[method-assign]


class MLXEmbedder:
    """EmbedderProvider backed by mlx-embeddings' SigLIP dual encoder (Apple Silicon only).

    Byte contract (shared with search/semantic.py): numpy.float32, L2-normalized
    before serialization, via .tobytes(). Normalizing at write time means
    search-time similarity is a plain dot product -- no per-query re-normalization
    of the whole matrix. The vector dimension is whatever SigLIP so400m produces
    (1152, not the 512 of classic CLIP -- not assumed/hardcoded anywhere;
    search/semantic.py infers it from the stored blob length).

    Never downloads anything: mlx_embeddings.load() accepts either an HF repo id
    (triggers a network fetch) or a local directory path (used as-is). This class
    only ever passes a local path, and checks for it first, so the app never
    silently reaches out to the network on first use.
    """

    def __init__(self, models_dir: Path) -> None:
        self._model_dir = models_dir / MODEL_DIR_NAME
        self._model = None
        self._processor = None

    def _ensure_loaded(self) -> None:
        if self._model is not None:
            return

        config_path = self._model_dir / "config.json"
        if config_path.is_symlink() and not config_path.exists():
            # Broken symlink: someone copied a HuggingFace cache "snapshot"
            # folder without its sibling "blobs" directory two levels up --
            # the symlink targets (../../blobs/<hash>) no longer resolve.
            raise ModelNotDownloaded(
                f"Model files in {self._model_dir} are broken symlinks pointing "
                f"to a missing 'blobs' folder (a HuggingFace cache copied "
                f"incompletely). Re-copy with `cp -RL` to dereference the "
                f"symlinks into real files, or re-download directly into this "
                f"folder."
            )
        if not config_path.exists():
            raise ModelNotDownloaded(
                f"Semantic search model not found in {self._model_dir}. "
                f"Download '{MODEL_REPO}' from Hugging Face and place its files "
                f"(config.json, *.safetensors, preprocessor_config.json, "
                f"tokenizer files) directly in a '{MODEL_DIR_NAME}' subfolder "
                f"there."
            )

        _patch_broken_tokenizer_registration()
        from mlx_embeddings import load

        self._model, self._processor = load(str(self._model_dir))

    def warm_up(self) -> None:
        """Blocking model load. Called from a background thread at app start so
        queries never pay the load cost. Raises ModelNotDownloaded if the model
        folder is missing/incomplete -- callers surface that as "unavailable"."""
        self._ensure_loaded()

    def embed_image(self, image_path: Path) -> bytes:
        import mlx.core as mx
        from PIL import Image

        self._ensure_loaded()
        assert self._model is not None and self._processor is not None

        image = Image.open(image_path).convert("RGB")
        inputs = self._processor(images=image, return_tensors="np")
        pixel_values = mx.array(inputs.pixel_values)
        # get_image_features (not the combined __call__) handles NCHW->NHWC
        # transpose and dtype cast internally, and is the only entry point
        # that works with image input alone (the combined forward pass
        # requires both modalities together).
        vec = np.asarray(self._model.get_image_features(pixel_values=pixel_values)[0], dtype=np.float32)
        return _l2_normalize(vec).tobytes()

    def embed_text(self, query: str) -> bytes:
        import mlx.core as mx

        self._ensure_loaded()
        assert self._model is not None and self._processor is not None

        inputs = self._processor(text=[query], padding="max_length", return_tensors="np")
        input_ids = mx.array(inputs.input_ids)
        vec = np.asarray(self._model.get_text_features(input_ids=input_ids)[0], dtype=np.float32)
        return _l2_normalize(vec).tobytes()


def _l2_normalize(vec: np.ndarray) -> np.ndarray:
    norm = np.linalg.norm(vec)
    return vec / norm if norm > 0 else vec
