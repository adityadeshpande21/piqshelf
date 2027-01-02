"""When the festivals fall. Most follow the moon, so their date differs every year.

The dates (month and day, from 2001 to 2035) are those of the "holidays" project of the
Vacanza team, for Maharashtra. Each festival lasts a few days around its date.
"""

from __future__ import annotations

from datetime import date, timedelta

_FIRST, _LAST = 2001, 2035


def _dates(text: str) -> dict[int, date]:
    return {
        year: date(year, int(day[:2]), int(day[2:]))
        for year, day in zip(range(_FIRST, _LAST + 1), text.split(), strict=True)
    }


# (name, days before, days after, dates)
_MOVING: tuple[tuple[str, int, int, dict[int, date]], ...] = (
    ("Makar Sankranti", 1, 1, _dates(
        "0114 0114 0114 0115 0114 0114 0115 0115 0114 0114 0115 0115 "
        "0114 0114 0115 0115 0114 0114 0115 0115 0114 0114 0114 0114 "
        "0114 0114 0115 0115 0114 0114 0115 0115 0114 0114 0115"
    )),
    ("Holi", 1, 5, _dates(
        "0310 0329 0318 0307 0326 0315 0304 0322 0311 0301 0320 0308 "
        "0327 0317 0306 0324 0313 0302 0321 0310 0329 0318 0308 0325 "
        "0314 0304 0322 0311 0301 0320 0309 0327 0316 0305 0324"
    )),
    ("Gudi Padwa", 0, 0, _dates(
        "0326 0413 0402 0321 0409 0330 0319 0406 0327 0316 0404 0323 "
        "0411 0331 0321 0408 0328 0318 0406 0325 0413 0402 0322 0409 "
        "0330 0319 0407 0327 0414 0403 0324 0411 0331 0321 0409"
    )),
    ("Raksha Bandhan", 1, 1, _dates(
        "0804 0822 0812 0829 0819 0809 0828 0816 0805 0824 0813 0802 "
        "0820 0810 0829 0818 0807 0826 0815 0803 0822 0811 0830 0819 "
        "0809 0828 0817 0805 0823 0813 0802 0820 0810 0829 0818"
    )),
    ("Dahi Handi", 0, 2, _dates(
        "0812 0831 0820 0907 0827 0816 0904 0824 0814 0902 0822 0810 "
        "0828 0818 0905 0825 0815 0903 0824 0812 0830 0819 0907 0826 "
        "0816 0904 0825 0813 0901 0821 0810 0828 0817 0906 0826"
    )),
    ("Ganeshotsav", 1, 11, _dates(
        "0822 0910 0831 0918 0907 0827 0915 0903 0823 0911 0901 0919 "
        "0909 0829 0917 0905 0825 0913 0902 0822 0910 0831 0919 0907 "
        "0827 0914 0904 0823 0911 0901 0920 0908 0828 0916 0905"
    )),
    ("Navratri", 0, 10, _dates(
        "1017 1007 0926 1014 1004 0923 1012 0930 0919 1008 0928 1016 "
        "1005 0925 1013 1001 0921 1010 0929 1017 1007 0926 1015 1003 "
        "0922 1011 0930 0919 1008 0928 1017 1005 0924 1013 1002"
    )),
    ("Diwali", 4, 4, _dates(
        "1114 1104 1025 1112 1101 1021 1109 1028 1017 1105 1026 1113 "
        "1103 1023 1111 1030 1019 1107 1027 1114 1104 1024 1112 1031 "
        "1020 1108 1029 1017 1105 1026 1114 1102 1022 1110 1030"
    )),
)


def festival_on(day: date) -> str | None:
    """The festival this day belongs to. None on ordinary days and outside 2001 to 2035."""
    if day.month == 12 and 20 <= day.day <= 26:
        return "Christmas"
    for name, before, after, dates in _MOVING:
        middle = dates.get(day.year)
        if middle and middle - timedelta(before) <= day <= middle + timedelta(after):
            return name
    return None


def is_known(day: date) -> bool:
    return _FIRST <= day.year <= _LAST
