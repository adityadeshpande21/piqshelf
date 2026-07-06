from pathlib import Path


class NullTagger:
    def tag(self, image_path: Path) -> list[str]:
        return []


class NullEmbedder:
    def warm_up(self) -> None:
        raise NotImplementedError("Semantic search is not available on this machine")

    def embed_image(self, image_path: Path) -> bytes:
        raise NotImplementedError("Semantic search is not available on this machine")

    def embed_text(self, query: str) -> bytes:
        raise NotImplementedError("Semantic search is not available on this machine")
