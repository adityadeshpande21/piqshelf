"""Says a Marathi or Hindi description in simple English, word by word.

This is no translator. Marathi names the place first, then the action, then who does it
("बर्फात खेळणारी मुले": snow, playing, children), so turning the order round gives English that the
picture model understands: "children playing snow".
"""

from __future__ import annotations

import re
import unicodedata

from photomanager.domain.marathi_words import LONGEST, NOTHING, PLACES, WORDS

_LETTERS = re.compile(r"[\u0900-\u097f]")
# What may follow the part of a word that stays the same: a vowel, then endings like "in" or "of".
_ENDING = re.compile(
    r"(?:[ािीुूेैोौंँ]|्या|्य|या|यां|ये|यी|्यां|व्या|वा|वे|वी|ल्या|ला|ली|ले)*"
    r"(?:तील|मधील|मध्ये|वरील|वरून|वर|तून|त|ने|नी|ला|ना|चा|ची|चे|च्या|चं|साठी|शी|कडे|हून|भोवती|ंनी|ंना|ों|"
    + "|".join(PLACES)
    + r")?(?:च|ही)?"
)


def is_marathi(text: str) -> bool:
    return bool(_LETTERS.search(text))


def _look_up(word: str) -> tuple[str, bool, str] | None:
    """(English, describes the next word, "under" and the like)"""
    for length in range(len(word), 1, -1):
        known = WORDS.get(word[:length])
        ending = word[length:]
        if known is not None and _ENDING.fullmatch(ending):
            place = next((english for marathi, english in PLACES.items() if ending.endswith(marathi)), "")
            return *known, place
    return None


def in_english(text: str) -> tuple[str, list[str]]:
    """(the description in English, the words that aren't known). "" if nothing is known."""
    clean = unicodedata.normalize("NFC", text).replace("ऱ", "र")
    words = re.findall(r"[\u0900-\u0963\u0970-\u097f\u200c\u200d]+|[A-Za-z0-9]+", clean)
    groups: list[list[str]] = []
    unknown: list[str] = []
    waiting: list[str] = []  # words that describe the next one
    i = 0
    while i < len(words):
        for size in range(min(LONGEST, len(words) - i), 0, -1):
            word = " ".join(words[i : i + size])
            hit = _look_up(word)
            if hit is not None:
                break
        else:
            size = 1
        i += size
        if hit is None:
            if word in PLACES and groups:
                groups[-1].insert(0, PLACES[word])
            elif not is_marathi(word):
                groups.append([*waiting, word])
                waiting = []
            elif word not in NOTHING:
                unknown.append(word)
            continue
        english, describes, place = hit
        if describes:
            waiting.append(english)
        elif english:
            groups.append([*([place] if place else []), *waiting, english])
            waiting = []
    if waiting:
        groups.append(waiting)
    return " ".join(w for group in reversed(groups) for w in group), unknown
