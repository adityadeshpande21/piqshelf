"""Marathi descriptions, said in simple English for the picture model."""

import pytest

from photomanager.search.marathi import in_english, is_marathi


@pytest.mark.parametrize(
    ("marathi", "english"),
    [
        ("पावसात छत्री", "umbrella rain"),
        ("लाल शर्ट घातलेला मुलगा", "boy wearing red shirt"),
        ("समुद्रकिनाऱ्यावर धावणारी मुलगी", "girl running beach"),
        ("झाडाखाली बसलेली आजी", "grandmother sitting under tree"),
        ("आजी आणि आजोबांचा फोटो", "grandfather grandmother"),
        ("स्विमिंग पूलमध्ये मुले", "children in swimming pool"),
        ("हळद लावलेली नवरी", "bride turmeric on face"),
        ("दोन कुत्रे भांडत आहेत", "fighting two dog"),
        ("दिवाळी cake", "cake diwali lamps"),
        ("बारिश में छाता", "umbrella rain"),
    ],
)
def test_says_it_in_english(marathi: str, english: str) -> None:
    assert in_english(marathi) == (english, [])


def test_tells_which_words_it_does_not_know() -> None:
    assert in_english("टणाटण मुलगा") == ("boy", ["टणाटण"])
    assert in_english("टणाटण") == ("", ["टणाटण"])


def test_knows_marathi_when_it_sees_it() -> None:
    assert is_marathi("Goa समुद्र") and not is_marathi("children at the beach")
