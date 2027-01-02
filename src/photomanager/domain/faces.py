"""Plain facts about faces and people, shared by every layer."""

from __future__ import annotations

from dataclasses import dataclass, field

# Faces weaker or smaller than this are kept, but never grouped or suggested.
MIN_SCORE, MIN_PIXELS = 0.8, 24


@dataclass
class FoundFace:
    """One face in one photo. The box is given as fractions of the upright photo."""

    x: float
    y: float
    w: float
    h: float
    score: float  # how sure the finder is that this is a face
    px: float  # width in pixels when the photo's long side is 1024
    turn: float  # 0 looks straight ahead, above 0.35 is a side view
    vector: bytes  # 128 half-precision numbers; close vectors mean the same person


@dataclass
class Face:
    id: int
    photo_id: int
    x: float
    y: float
    w: float
    h: float
    person_id: int | None = None
    sure: bool = False  # True if the user said who this is
    person_name: str | None = None


@dataclass
class Person:
    """`name` is None for a group of look-alike faces nobody has named yet."""

    id: int
    name: str | None
    photo_count: int = 0
    cover_face_id: int | None = None
    hidden: bool = False


@dataclass
class Grouping:
    """The outcome of sorting faces into people."""

    known: list[tuple[int, int]] = field(default_factory=list)  # (person_id, face_id) to add
    groups: list[list[int]] = field(default_factory=list)  # face ids of each new, unnamed person
