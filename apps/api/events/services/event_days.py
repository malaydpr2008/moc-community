"""When the rights of event admins and the tasks of volunteers begin and end (ADR 0016)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from django.conf import settings
from django.utils import timezone

from events.models import Festival

PREPARE_DAYS = 5
NIGHT_END = time(4)  # A program that ends after midnight still belongs to its day.
CORRECT_UNTIL = time(20)
WHOLE_EVENT = "ALL"


@dataclass(frozen=True)
class EventDays:
    prepare_from: datetime
    live_from: datetime
    live_until: datetime
    ends_at: datetime


def _at(day: date, at: time) -> datetime:
    return datetime.combine(day, at, tzinfo=ZoneInfo(settings.COMMUNITY_TIME_ZONE))


def day_of(moment: datetime) -> date:
    """The event day something belongs to: half past midnight is still the evening before."""
    local = timezone.localtime(moment, ZoneInfo(settings.COMMUNITY_TIME_ZONE))
    return (local - timedelta(hours=NIGHT_END.hour)).date()


def day_window(day: date) -> tuple[datetime, datetime]:
    """From and until of an event day."""
    return _at(day, NIGHT_END), _at(day + timedelta(days=1), NIGHT_END)


def last_day(festival: Festival) -> date | None:
    return festival.end_date or festival.start_date


def event_days(festival: Festival) -> EventDays | None:
    """Prepare, event days, corrections. None for an event without a date."""
    first, last = festival.start_date, last_day(festival)
    if first is None or last is None:
        return None
    after = last + timedelta(days=1)
    return EventDays(
        prepare_from=_at(first - timedelta(days=PREPARE_DAYS), time(0)),
        live_from=_at(first, time(0)),
        live_until=_at(after, NIGHT_END),
        ends_at=_at(after, CORRECT_UNTIL),
    )


def half_day_hours(festival: Festival, half_day: str) -> tuple[datetime, datetime] | None:
    """From and until of a task. Mornings and afternoons overlap, so that nobody is cut off."""
    days = event_days(festival)
    if days is None:
        return None
    if half_day == WHOLE_EVENT:
        return days.prepare_from, days.ends_at
    day = festival.start_date + timedelta(days=int(half_day[:-1]) - 1)  # type: ignore[operator]
    if half_day[-1] == "M":
        return _at(day, NIGHT_END), _at(day, time(15))
    return _at(day, time(12)), _at(day + timedelta(days=1), NIGHT_END)


def event_day_number(festival: Festival, on: date) -> int:
    """1 for the first day; days before and after count as the first and the last day."""
    first, last = festival.start_date, last_day(festival)
    if first is None or last is None:
        return 1
    return (min(max(on, first), last) - first).days + 1


def day_count(festival: Festival) -> int:
    first, last = festival.start_date, last_day(festival)
    if first is None or last is None:
        return 1
    return min(max((last - first).days + 1, 1), 9)


def known_half_days(festival: Festival) -> list[str]:
    """ "1M" is the morning of day 1, "2A" the afternoon of day 2."""
    return [f"{day}{part}" for day in range(1, day_count(festival) + 1) for part in "MA"]
