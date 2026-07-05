from pathlib import Path


class NullTagger:
    def tag(self, image_path: Path) -> list[str]:
        return []


class NullEmbedder:
    def embed_image(self, image_path: Path) -> bytes:
        raise NotImplementedError("Embeddings are a Phase 2 feature")

    def embed_text(self, query: str) -> bytes:
        raise NotImplementedError("Embeddings are a Phase 2 feature")
