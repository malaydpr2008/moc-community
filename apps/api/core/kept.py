"""One answer for many phones: kept for some seconds, and made anew by one request only."""

from __future__ import annotations

import time
from collections.abc import Callable
from typing import Any

from django.core.cache import cache

# While one request makes the new answer, the others get the old one, but not for ever.
LONGER = 20
BUSY = 10


def kept(key: str, seconds: int, make: Callable[[], Any]) -> Any:
    """What `make` gives, kept for so many seconds. When it is old, one request makes it anew, and
    those that come meanwhile get the old one. Otherwise a crowd would make the same answer many
    times at the same moment, and everybody would wait. `cache.delete(key)` throws it away."""
    found = cache.get(key)
    if found is not None:
        value, until = found
        if time.time() < until or not cache.add(f"{key}:busy", True, BUSY):
            return value
    try:
        value = make()
        cache.set(key, (value, time.time() + seconds), seconds + LONGER)
    finally:
        cache.delete(f"{key}:busy")
    return value
