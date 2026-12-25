"""The name and the village of an entry as (English, Hindi), as everybody may read them. One of the
two may be empty; the page then shows the other one."""

from __future__ import annotations

from events.models import EventRegistration


def entry_name(entry: EventRegistration | None) -> tuple[str, str]:
    if entry is None:
        return "", ""
    if entry.team is not None:
        return entry.team.name, entry.team.name_hi
    if entry.member is not None:
        return entry.member.full_name, entry.member.full_name_hi
    return "", ""


def entry_village(entry: EventRegistration | None) -> tuple[str, str]:
    """A team has none."""
    if entry is None or entry.member is None:
        return "", ""
    return entry.member.village_unit, entry.member.village_unit_hi
