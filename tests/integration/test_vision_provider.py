import sys
from pathlib import Path

import pytest

FIXTURES = Path(__file__).parent.parent / "fixtures"

pytestmark = pytest.mark.skipif(sys.platform != "darwin", reason="Vision.framework is macOS-only")


def test_vision_tagger_returns_list_without_crashing() -> None:
    from photomanager.ai.vision_provider import VisionTagger

    tagger = VisionTagger()
    for fixture in sorted(FIXTURES.glob("*.jpg")):
        tags = tagger.tag(fixture)
        assert isinstance(tags, list)
        assert all(isinstance(t, str) for t in tags)
