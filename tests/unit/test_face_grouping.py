import numpy as np

from photomanager.indexing import face_grouping
from photomanager.indexing.face_grouping import closeness, group_faces


def someone(rng: np.random.Generator, photos: int, spread: float = 0.6) -> np.ndarray:
    """Faces of one person: one direction plus a little difference in every photo."""
    base = rng.standard_normal(128)
    faces = base / np.linalg.norm(base) + spread * rng.standard_normal((photos, 128)) / 128**0.5
    return (faces / np.linalg.norm(faces, axis=1, keepdims=True)).astype(np.float32)


def setup(monkeypatch, counts=(6, 5, 4)):  # type: ignore[no-untyped-def]
    monkeypatch.setattr(face_grouping, "looks_young", lambda v: np.zeros(len(v), bool))
    rng = np.random.default_rng(3)
    vectors = np.concatenate([someone(rng, n) for n in counts])
    who = np.repeat(np.arange(len(counts)), counts)
    n = len(vectors)
    return {
        "face_ids": np.arange(1, n + 1),
        "photo_ids": np.arange(101, 101 + n),
        "person_ids": np.zeros(n, np.int64),
        "turns": np.zeros(n, np.float32),
        "vectors": vectors,
        "refused": set(),
    }, who


def test_people_are_told_apart(monkeypatch) -> None:  # type: ignore[no-untyped-def]
    args, who = setup(monkeypatch)
    out = group_faces(**args)
    assert out.known == []
    assert sorted(sorted(g) for g in out.groups) == [
        list(np.flatnonzero(who == p) + 1) for p in range(3)
    ]


def test_two_photos_are_not_enough_to_ask(monkeypatch) -> None:  # type: ignore[no-untyped-def]
    args, _ = setup(monkeypatch, counts=(5, 2))
    assert [sorted(g) for g in group_faces(**args).groups] == [[1, 2, 3, 4, 5]]


def test_new_faces_join_a_named_person_unless_refused(monkeypatch) -> None:  # type: ignore[no-untyped-def]
    args, who = setup(monkeypatch)
    args["person_ids"][:3] = 77
    args["refused"] = {(5, 77)}
    out = group_faces(**args)
    assert sorted(out.known) == [(77, 4), (77, 6)]
    assert len(out.groups) == 2


def test_nobody_is_in_a_photo_twice(monkeypatch) -> None:  # type: ignore[no-untyped-def]
    args, _ = setup(monkeypatch)
    args["photo_ids"][4] = args["photo_ids"][3]  # two look-alikes in one photo
    args["photo_ids"][5] = args["photo_ids"][0]  # and one beside a face that is already named
    args["person_ids"][:3] = 77
    out = group_faces(**args)
    assert len(out.known) == 1 and out.known[0][1] in (4, 5)


def test_side_views_need_a_closer_match(monkeypatch) -> None:  # type: ignore[no-untyped-def]
    args, _ = setup(monkeypatch, counts=(6,))
    similarity = args["vectors"] @ args["vectors"].T
    low = similarity[~np.eye(6, dtype=bool)]
    monkeypatch.setattr(face_grouping, "ASIDE", float(low.max()) + 0.01)
    assert len(group_faces(**args).groups) == 1
    args["turns"][:] = 0.5
    assert group_faces(**args).groups == []


def test_nothing_to_group(monkeypatch) -> None:  # type: ignore[no-untyped-def]
    args, _ = setup(monkeypatch, counts=(1,))
    assert group_faces(**args).groups == []


def test_closeness_uses_the_best_matches() -> None:
    mine = np.eye(5, 128, dtype=np.float32)
    score = closeness(np.stack([mine[:3].sum(0) / 3**0.5, mine[4] * 0 - mine[0]]), mine)
    assert score[0] > 0.5 and score[1] < 0.1


def test_someone_with_very_many_photos(monkeypatch) -> None:  # type: ignore[no-untyped-def]
    """Thinning the matches of a large group must not split it or mix it with others."""
    args, who = setup(monkeypatch, counts=(1500, 40, 700, 5))
    out = group_faces(**args)
    assert sorted(len(g) for g in out.groups) == [5, 40, 700, 1500]
    for group in out.groups:
        assert len({who[i - 1] for i in group}) == 1

    args["person_ids"][:1490] = 77  # most of them are named: only a sample is compared
    out = group_faces(**args)
    assert sorted(out.known) == [(77, i) for i in range(1491, 1501)]
    assert sorted(len(g) for g in out.groups) == [5, 40, 700]


def test_everyone_is_named_already(monkeypatch) -> None:  # type: ignore[no-untyped-def]
    args, who = setup(monkeypatch)
    args["person_ids"][:] = who + 1
    out = group_faces(**args)
    assert out.known == [] and out.groups == []
