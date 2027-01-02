from datetime import date

from photomanager.search.filters import DateRange, FilterSet
from photomanager.search.query_builder import build_where


def test_default_filters_indexed_only() -> None:
    sql, params = build_where(FilterSet())
    assert "status = 'indexed'" in sql
    assert params == []


def test_favorite_only() -> None:
    sql, params = build_where(FilterSet(favorite_only=True))
    assert "favorite = 1" in sql
    assert "status = 'indexed'" in sql


def test_place_filter() -> None:
    sql, params = build_where(FilterSet(place="Mumbai"))
    assert "place LIKE ?" in sql
    assert "%Mumbai%" in params


def test_camera_filter() -> None:
    sql, params = build_where(FilterSet(camera="iPhone 15"))
    assert "camera = ?" in sql
    assert "iPhone 15" in params


def test_tags_filter() -> None:
    sql, params = build_where(FilterSet(tags=["beach", "Sunset"]))
    assert sql.count("name_lower = ?") == 2  # a photo has to have both
    assert "beach" in params
    assert "sunset" in params  # lowercased


def test_date_range_start_only() -> None:
    sql, params = build_where(FilterSet(date_range=DateRange(start=date(2023, 1, 1))))
    assert "taken_at >=" in sql
    assert len(params) == 1


def test_date_range_both() -> None:
    sql, params = build_where(
        FilterSet(date_range=DateRange(start=date(2023, 1, 1), end=date(2023, 12, 31)))
    )
    assert "taken_at >=" in sql
    assert "taken_at <=" in sql
    assert len(params) == 2


def test_combined_filters() -> None:
    sql, params = build_where(
        FilterSet(place="Paris", camera="Canon", favorite_only=True)
    )
    assert sql.count("AND") >= 2
    assert "Paris" in str(params)
    assert "Canon" in str(params)
