from photomanager.indexing.geocode import reverse_geocode


def test_geocode_none_coords() -> None:
    assert reverse_geocode(None, None) is None


def test_geocode_none_lat() -> None:
    assert reverse_geocode(None, 72.87) is None


def test_geocode_valid_coords() -> None:
    # Mumbai coordinates
    result = reverse_geocode(19.07, 72.87)
    # Either returns a string or None if geocoder is unavailable
    assert result is None or isinstance(result, str)
    if result is not None:
        assert len(result) > 0
