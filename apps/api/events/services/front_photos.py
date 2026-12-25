"""Spec 075: which photos of participants stand on the front page. Those of admins and journalists
come there by themselves (`entry_photos.add`). They choose from the others with a tap, and nobody
has to: what nobody taps stays on the page of the participant."""

from __future__ import annotations

from typing import Any

from django.db import transaction
from django.db.models import QuerySet
from django.utils import timezone

from accounts.models import MemberProfile
from core.history import record
from events.models import EntryPhoto, Festival
from events.services import entry_photos
from events.services.entry_photos import EVENT

Front = EntryPhoto.Front
NEW_ROWS = 60  # The newest. The rest comes when these are looked at.
OTHER_ROWS = 200


def _photos(festival: Festival, front: str) -> QuerySet[EntryPhoto]:
    return entry_photos.shown().filter(**{EVENT: festival}, front=front)


def on_front(festival: Festival) -> QuerySet[EntryPhoto]:
    """What visitors see there. A reported or hidden photo is not in `shown()`."""
    return _photos(festival, Front.ON).filter(front_at__isnull=False)


def new_count(festival: Festival) -> int:
    return _photos(festival, Front.NEW).count()


def desk(festival: Festival) -> dict[str, Any]:
    """For those who choose: what nobody has looked at, what is there, and what was not chosen."""
    groups = entry_photos.groups_with_entries(festival)

    def rows(front: str, order: str, limit: int) -> list[dict[str, Any]]:
        photos = _photos(festival, front).order_by(order, "-id")[:limit]
        return [_row(p, groups) for p in photos]

    return {
        "event_title": festival.title,
        "event_title_hi": festival.title_hi,
        "new": rows(Front.NEW, "-created_at", NEW_ROWS),
        "new_count": new_count(festival),
        "on": rows(Front.ON, "-front_at", OTHER_ROWS),
        "other": rows(Front.OFF, "-created_at", OTHER_ROWS),
    }


def _row(photo: EntryPhoto, groups: dict) -> dict[str, Any]:
    entry = photo.registration
    return {
        "id": photo.pk,
        **entry_photos.both_names(entry),
        **entry_photos.programme(entry.category, groups),
        "created_at": photo.created_at,
    }


@transaction.atomic
def choose(festival: Festival, changes: list[dict[str, Any]], member: MemberProfile) -> None:
    """Each change says how the page showed the photo. If somebody else has decided meanwhile, their
    choice stays, and the answer shows it."""
    wanted = {change["id"]: change for change in changes}
    photos = (
        EntryPhoto.objects.select_for_update(of=("self",))
        .filter(**{EVENT: festival}, pk__in=wanted)
        .select_related("registration__member", "registration__team")
    )
    for photo in photos:
        change = wanted[photo.pk]
        was, now = photo.front, change["front"]
        if was != change["was"] or was == now:
            continue
        photo.front, photo.front_by = now, member
        if now == Front.ON:
            photo.front_at = photo.front_at or timezone.now()
        elif now == Front.NEW:
            photo.front_at = None  # Undo: it was never there.
        photo.save(update_fields=["front", "front_by", "front_at"])
        if Front.ON in (was, now):
            action = "photo.front_on" if now == Front.ON else "photo.front_off"
            record(member, action, "entry_photo", photo.pk, photo.registration.display_name)
