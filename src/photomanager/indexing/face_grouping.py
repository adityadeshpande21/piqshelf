"""Decides which faces belong together. Pure arithmetic: no database, no files.

The limits come from tests on public photos. Young children are confused about 34 times
more often than adults and side views are unreliable too, so both need a closer match.
Everything between "sure" and "no" is a question for the user, never a silent guess.
"""

from __future__ import annotations

import os
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
from numpy.typing import NDArray

from photomanager.domain.faces import Grouping

SURE, MAYBE = 0.55, 0.42  # the same person; worth asking about
YOUNG, MAYBE_YOUNG = 0.65, 0.50
ASIDE, SIDE_VIEW = 0.68, 0.35
LEAST = 3  # a group needs this many photos before the user is asked about it
NEAREST, SAMPLE, REFERENCES = 20, 200, 300

Floats = NDArray[np.float32]
Ints = NDArray[np.int64]

_YOUNG: Floats = np.load(Path(__file__).parent.parent / "ai" / "assets" / "young.npy")


def looks_young(vectors: Floats) -> NDArray[np.bool_]:
    """Which faces look like a child under about 10 (learned from FairFace, CC BY 4.0)."""
    return np.asarray(np.asarray(vectors, np.float32) @ _YOUNG[:128] + _YOUNG[128] > 0, np.bool_)


def _pairs(
    vectors: Floats, rows: Ints, columns: Ints, limit: float, tick: Callable[[int, int], None]
) -> tuple[Ints, Ints, Floats]:
    """(a, b, similarity) for up to NEAREST look-alikes of every face in `rows`, looked for
    among `columns`.

    Someone with thousands of photos has thousands of look-alikes per face. Those are thinned
    to an even sample of SAMPLE before the closest are picked, which changes nothing for
    smaller groups and keeps a million faces manageable.
    """
    step, others = 512, vectors[columns]

    def block(start: int) -> tuple[Ints, Ints, Floats]:
        here = rows[start : start + step]
        similarity = vectors[here] @ others.T
        hit = np.flatnonzero(similarity > limit)
        a, b = hit // len(others), hit % len(others)
        count = np.bincount(a, minlength=len(here))
        if len(a) and count.max() > SAMPLE:
            place = np.arange(len(a)) - (np.cumsum(count) - count)[a]
            every = np.ceil(count / SAMPLE).astype(np.int64)[a]
            thin = place % every == 0
            a, b = a[thin], b[thin]
        how = similarity[a, b]
        other = here[a] != columns[b]  # a face is not its own look-alike
        a, b, how = a[other], b[other], how[other]
        order = np.lexsort((-how, a))
        a, b, how = a[order], b[order], how[order]
        keep = np.arange(len(a)) - np.searchsorted(a, a) < NEAREST
        return here[a[keep]], columns[b[keep]], how[keep]

    out, n = [], len(rows)
    with ThreadPoolExecutor(max(1, min(4, (os.cpu_count() or 2) // 2))) as pool:
        for i, part in enumerate(pool.map(block, range(0, n, step))):
            out.append(part)
            tick(min((i + 1) * step, n), n)
    return (
        np.concatenate([p[0] for p in out]),
        np.concatenate([p[1] for p in out]),
        np.concatenate([p[2] for p in out]),
    )


def _references(person_ids: Ints) -> Ints:
    """Up to REFERENCES faces of every known person, spread evenly over all of theirs. New
    faces are compared with these instead of with everything."""
    known = np.flatnonzero(person_ids > 0)
    known = known[np.argsort(person_ids[known], kind="stable")]
    owner = person_ids[known]
    first = np.searchsorted(owner, owner)
    count = np.searchsorted(owner, owner, side="right") - first
    every = np.ceil(count / REFERENCES).astype(np.int64)
    return np.asarray(known[(np.arange(len(known)) - first) % every == 0], np.int64)


def _spread(n: int, a: Ints, b: Ints, how: Floats, fixed: Ints, rounds: int = 40) -> Ints:
    """Each face repeatedly takes the label that most of its look-alikes have. Unlike simply
    chaining look-alikes together, one false match can't fuse two people."""
    label, held, rng = np.arange(n, dtype=np.int64), fixed >= 0, np.random.default_rng(0)
    label[held] = fixed[held]
    if not len(a):
        return label
    weight = how.astype(np.float64) ** 4
    a, b, weight = np.concatenate([a, b]), np.concatenate([b, a]), np.concatenate([weight, weight])
    one = np.unique(a * n + b, return_index=True)[1]
    a, b, weight = a[one], b[one], weight[one]
    for _ in range(rounds):
        key = a * n + label[b]
        order = np.argsort(key, kind="stable")
        key = key[order]
        first = np.flatnonzero(np.r_[True, key[1:] != key[:-1]])
        total = np.add.reduceat(weight[order], first)
        node, choice = key[first] // n, key[first] % n
        rank = np.lexsort((choice, -total, node))
        lead = np.flatnonzero(np.r_[True, node[rank][1:] != node[rank][:-1]])
        new = label.copy()
        new[node[rank][lead]] = choice[rank][lead]
        new = np.where(held, label, new)
        if (new == label).all():
            break
        label = np.where(rng.random(n) < 0.7, new, label)  # all at once would swap pairs forever
    return label


def group_faces(
    face_ids: Ints,
    photo_ids: Ints,
    person_ids: Ints,
    turns: Floats,
    vectors: Floats,
    refused: set[tuple[int, int]],
    only: NDArray[np.bool_] | None = None,
    tick: Callable[[int, int], None] = lambda *_: None,
) -> Grouping:
    """Adds new faces to people the user already named, and gathers the rest into groups.

    `person_ids` is 0 for faces that belong to nobody yet. `refused` holds the (face, person)
    pairs the user said no to. Faces that already have a person never move. With `only`, just
    those faces are placed: quick, for a few new photos in a large library.
    """
    n = len(face_ids)
    if n < 2:
        return Grouping()
    free = np.flatnonzero((person_ids == 0) & (True if only is None else only))
    if not len(free):
        return Grouping()
    columns = np.concatenate([free, _references(person_ids)])
    a, b, how = _pairs(vectors, free, columns, SURE, tick)
    child, aside = looks_young(vectors), turns > SIDE_VIEW
    need = np.full(len(a), SURE, np.float32)
    need[child[a] | child[b]] = YOUNG
    need[aside[a] | aside[b]] = ASIDE
    close = how > need
    a, b, how = a[close], b[close], how[close]

    fixed = np.full(n, -1, np.int64)
    for person in np.unique(person_ids[person_ids > 0]):
        mine = np.flatnonzero(person_ids == person)
        fixed[mine] = mine[0]
    label = _spread(n, a, b, how, fixed)
    owner = {int(fixed[i]): int(person_ids[i]) for i in np.flatnonzero(fixed >= 0)}

    best = np.zeros(n, np.float32)
    np.maximum.at(best, a, how)
    taken = {(int(p), int(f)) for p, f in zip(person_ids, photo_ids, strict=True) if p}
    out, loose = Grouping(), dict[int, list[int]]()
    for i in map(int, np.argsort(-best, kind="stable")):
        if person_ids[i] or (only is not None and not only[i]):
            continue
        person = owner.get(int(label[i]))
        if person is None:
            loose.setdefault(int(label[i]), []).append(i)
            continue
        spot = (person, int(photo_ids[i]))
        # Nobody is in a photo twice, so the best match in each photo wins.
        if spot not in taken and (int(face_ids[i]), person) not in refused:
            taken.add(spot)
            out.known.append((person, int(face_ids[i])))
    for members in loose.values():
        one: dict[int, int] = {}
        for i in members:
            one.setdefault(int(photo_ids[i]), int(face_ids[i]))
        if len(one) >= LEAST:
            out.groups.append(list(one.values()))
    return out


def closeness(candidates: Floats, mine: Floats) -> Floats:
    """How much each candidate resembles a person: the average of its three best matches."""
    out = []
    for start in range(0, len(candidates), 50_000):
        similarity = candidates[start : start + 50_000] @ mine.T
        top = min(3, similarity.shape[1])
        out.append(np.partition(similarity, -top, axis=1)[:, -top:].mean(1))
    return np.concatenate(out) if out else np.zeros(0, np.float32)


def asking_limit(mine: Floats) -> float:
    """From how close a match "Is this the same person?" is worth asking."""
    return MAYBE_YOUNG if looks_young(mine).mean() > 0.5 else MAYBE
