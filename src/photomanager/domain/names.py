from __future__ import annotations

import re
from datetime import UTC, datetime

_STAMP = re.compile(
    r"(?<!\d)(19[89]\d|20\d\d)[-_.]?(0[1-9]|1[0-2])[-_.]?(0[1-9]|[12]\d|3[01])"
    r"(?:[-_ .T]+(?:at[ ])?([01]\d|2[0-3])[-_.]?([0-5]\d)[-_.]?([0-5]\d))?(?!\d)"
)


def date_from_name(filename: str) -> datetime | None:
    """WhatsApp and most phones put the date in the file name: IMG-20231112-WA0007.jpg. It is
    often the only date there is. Without a time the photo is placed at noon."""
    found = _STAMP.search(filename)
    if found is None:
        return None
    year, month, day = (int(found[n]) for n in (1, 2, 3))
    hour, minute, second = (int(found[n]) for n in (4, 5, 6)) if found[4] else (12, 0, 0)
    try:
        taken = datetime(year, month, day, hour, minute, second, tzinfo=UTC)
    except ValueError:
        return None  # such as 31 February
    return taken if taken.year <= datetime.now(tz=UTC).year else None
