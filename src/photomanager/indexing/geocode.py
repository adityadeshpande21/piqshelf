from __future__ import annotations

_geocoder_available = False
try:
    import reverse_geocoder as _rg
    _geocoder_available = True
except ImportError:
    pass


def reverse_geocode(lat: float | None, lon: float | None) -> str | None:
    if lat is None or lon is None or not _geocoder_available:
        return None
    try:
        # mode=1: in this process. The default starts worker processes for every photo.
        results = _rg.search([(lat, lon)], mode=1, verbose=False)
        if results:
            r = results[0]
            city = r.get("name", "")
            cc = r.get("cc", "")
            parts = [p for p in (city, cc) if p]
            return ", ".join(parts) if parts else None
    except Exception:
        pass
    return None
