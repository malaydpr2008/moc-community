"""Spec 064: photos of the entries of stage programmes. Everybody may look, whoever is signed in may
add, nobody asks an admin first. One report hides a photo until an admin has looked at it."""

from __future__ import annotations

from typing import Any
from uuid import UUID

from django.db import transaction
from django.db.models import Count, Exists, OuterRef, Q, QuerySet
from django.db.models.signals import post_delete
from django.dispatch import receiver
from django.utils import timezone

from accounts.models import MemberProfile
from accounts.services.family import people_of_account
from accounts.services.person_numbers import find_person, person_number
from core.history import record
from core.private_images import (
    PrivateImageError,
    ratio_of,
    sanitize_private_image,
    small_copy,
)
from events.models import (
    EntryPhoto,
    EventCategory,
    EventRegistration,
    Festival,
    NewsPost,
    PhotoStop,
)
from events.permissions import can_post_notice, can_send_news
from events.services.caps import ACTIVE_STATUSES
from events.services.event_days import event_days
from events.services.names import entry_name

State, Front = EntryPhoto.State, EntryPhoto.Front
MAX_OF_ENTRY = 30
MAX_OF_PERSON = 10  # For each entry.
HIDDEN_ROWS = 100
DECISIONS = ("SHOW", "HIDE", "MOVE")
STOP_KINDS = ("EVENT", "PROGRAMME", "ENTRY", "PERSON")

EVENT = "registration__category__module__festival"


class PhotoError(Exception):
    def __init__(self, code: str, http_status: int = 409) -> None:
        super().__init__(code)
        self.code, self.http_status = code, http_status


@receiver(post_delete, sender=EntryPhoto)
def _drop_files(instance: EntryPhoto, **_: Any) -> None:
    """The files go with the row, however it goes: removed, with its entry or with its event."""
    for file in (instance.photo, instance.photo_small):
        if file:
            transaction.on_commit(lambda f=file: f.storage.delete(f.name), robust=True)


# ---- Which entries, which photos ---------------------------------------------------------------


def entries(festival: Festival) -> QuerySet[EventRegistration]:
    return (
        EventRegistration.objects.filter(
            category__module__festival=festival, status__in=ACTIVE_STATUSES
        )
        .select_related("category__module__festival", "member", "team")
        .prefetch_related("team__members__member")
    )


def find_entry(festival: Festival, entry_id: UUID, *, lock: bool = False) -> EventRegistration:
    rows = entries(festival)
    if lock:
        rows = rows.select_for_update(of=("self",))
    entry = rows.filter(pk=entry_id).first()
    if entry is None or not entry.category.is_stage:
        raise PhotoError("entry_gone", 404)
    return entry


def _with_event() -> QuerySet[EntryPhoto]:
    return EntryPhoto.objects.select_related(
        f"{EVENT}", "registration__member", "registration__team", "added_by"
    )


def shown() -> QuerySet[EntryPhoto]:
    """What visitors see: not hidden, the entry still takes part, and no stop on it or on whoever
    added the photo."""
    return (
        _with_event()
        .filter(state=State.SHOWN, registration__status__in=ACTIVE_STATUSES)
        .exclude(Exists(PhotoStop.objects.filter(registration=OuterRef("registration"))))
        .exclude(
            Exists(PhotoStop.objects.filter(member=OuterRef("added_by"), festival=OuterRef(EVENT)))
        )
    )


def reported(festival: Festival) -> QuerySet[EntryPhoto]:
    return _with_event().filter(**{EVENT: festival}, reported_at__isnull=False)


def may_see(member: MemberProfile | None, photo: EntryPhoto) -> bool:
    return shown().filter(pk=photo.pk).exists() or can_post_notice(
        member, photo.registration.category.module.festival_id
    )


def people(entry: EventRegistration) -> list[MemberProfile]:
    if entry.team is not None:
        return [m.member for m in entry.team.members.all() if m.member is not None]
    return [entry.member] if entry.member is not None else []


def _own(member: MemberProfile | None, entry: EventRegistration) -> bool:
    """The entry is theirs, or of a child linked to them."""
    if member is None:
        return False
    mine = {person.pk for person, _ in people_of_account(member)}
    return any(p.pk in mine for p in people(entry))


# ---- Looking -----------------------------------------------------------------------------------


def _why_not(member: MemberProfile | None, entry: EventRegistration, stops: list[PhotoStop]) -> str:
    """Why nobody, or this person, can add a photo to the entry now. Empty when they can."""
    days, now = event_days(entry.category.module.festival), timezone.now()
    if days is None or now < days.live_from:
        return "not_yet"
    if now >= days.ends_at:
        return "event_over"
    for stop in stops:
        if stop.member_id is not None:
            if member is not None and stop.member_id == member.pk:
                return "you_are_stopped"
        elif stop.registration_id is not None:
            if stop.registration_id == entry.pk:
                return "no_photos_here"
        elif stop.category_id in (None, entry.category_id):
            return "no_photos_here"
    photos = EntryPhoto.objects.filter(registration=entry)
    if member and photos.filter(added_by=member).count() >= MAX_OF_PERSON:
        return "your_limit"
    return "entry_full" if photos.filter(state=State.SHOWN).count() >= MAX_OF_ENTRY else ""


def groups_with_entries(festival: Festival) -> dict[UUID, set[UUID]]:
    """The groups of each game that somebody is entered in."""
    found: dict[UUID, set[UUID]] = {}
    rows = EventRegistration.objects.filter(
        category__module__festival=festival, status__in=ACTIVE_STATUSES
    )
    for game, group in rows.order_by().values_list("category__module", "category").distinct():
        found.setdefault(game, set()).add(group)
    return found


def programme(category: EventCategory, groups: dict[UUID, set[UUID]]) -> dict[str, str]:
    """A programme with one common list is called only by its name, without "Open to all"."""
    module = category.module
    several = len(groups.get(module.pk, set()) | {category.pk}) > 1
    return {
        "game": module.name,
        "game_hi": module.name_hi,
        "group": category.name if several else "",
        "group_hi": category.name_hi if several else "",
    }


def both_names(entry: EventRegistration) -> dict[str, str]:
    name, name_hi = entry_name(entry)
    return {"name": name, "name_hi": name_hi}


def page_number(entry: EventRegistration) -> str:
    """The number whose page shows the photos of this entry. Empty when nobody has one."""
    return next((n for n in map(person_number, people(entry)) if n), "")


def _photo(photo: EntryPhoto, member: MemberProfile | None, *, admin: bool, own: bool) -> dict:
    added_by = photo.added_by if admin else None
    return {
        "id": photo.pk,
        "can_remove": admin or own or (member is not None and photo.added_by_id == member.pk),
        "added_by": added_by.full_name if added_by else "",
        "added_by_id": added_by.pk if added_by else None,
    }


def of_person(festival: Festival, number: str, member: MemberProfile | None) -> dict[str, Any]:
    """The photos of everything this person does on a stage. An old number leads there too."""
    person = find_person(number)
    if person is None:
        raise PhotoError("not_found", 404)
    admin = can_post_notice(member, festival.pk)
    mine = entries(festival).filter(Q(member=person) | Q(team__members__member=person)).distinct()
    stops = list(PhotoStop.objects.filter(festival=festival))
    groups = groups_with_entries(festival)
    found = []
    for entry in mine:
        if not entry.category.is_stage:
            continue
        own = _own(member, entry)
        photos = [
            _photo(p, member, admin=admin, own=own) for p in shown().filter(registration=entry)
        ]
        why_not = _why_not(member, entry, stops)
        found.append(
            {
                "entry_id": entry.pk,
                **programme(entry.category, groups),
                "why_not": why_not,
                "photos": photos,
                "stopped": admin and any(s.registration_id == entry.pk for s in stops),
            }
        )
    return {"number": person_number(person), "is_admin": admin, "entries": found}


# ---- Adding, reporting, removing ---------------------------------------------------------------


def add(
    festival: Festival, member: MemberProfile, photo_id: UUID, entry_id: UUID, upload: Any
) -> tuple[EntryPhoto, bool]:
    """(photo, whether it is new): sending it again changes nothing."""
    before = EntryPhoto.objects.filter(pk=photo_id).first()
    if before is not None:
        if before.added_by_id != member.pk:
            raise PhotoError("already_used")
        return before, False
    entry = find_entry(festival, entry_id)
    _need_open(festival, member, entry)
    try:
        clean = sanitize_private_image(upload)
    except PrivateImageError as exc:
        raise PhotoError(exc.code, exc.http_status) from exc
    photo = EntryPhoto(pk=photo_id, registration=entry, added_by=member, ratio=ratio_of(clean))
    if can_send_news(member, festival.pk):
        # Spec 075: what admins and journalists take comes to the front page by itself.
        photo.front, photo.front_at, photo.front_by = Front.ON, timezone.now(), member
    try:
        photo.photo_small.save("small.jpg", small_copy(clean), save=False)
        photo.photo.save("photo.jpg", clean, save=False)
        with transaction.atomic():
            # Two photos in the same moment: the limits are counted one after the other.
            entry = find_entry(festival, entry_id, lock=True)
            _need_open(festival, member, entry)
            photo.save(force_insert=True)
    except Exception:
        for file in (photo.photo, photo.photo_small):
            if file:
                file.storage.delete(file.name)
        # The same photo came twice at once, and the other request was first.
        same = EntryPhoto.objects.filter(pk=photo_id, added_by=member).first()
        if same is not None:
            return same, False
        raise
    return photo, True


def _need_open(festival: Festival, member: MemberProfile, entry: EventRegistration) -> None:
    if why := _why_not(member, entry, list(PhotoStop.objects.filter(festival=festival))):
        raise PhotoError(why, 403 if why == "you_are_stopped" else 409)


@transaction.atomic
def report(photo_id: UUID) -> None:
    """Hides it at once. One that an admin has looked at stays, and the admin is asked again."""
    photo = EntryPhoto.objects.select_for_update().filter(pk=photo_id).first()
    if photo is None or photo.reported_at is not None or photo.state == State.HIDDEN:
        return
    photo.reported_at = timezone.now()
    if not photo.checked:
        photo.state = State.HIDDEN
    photo.save(update_fields=["reported_at", "state"])


@transaction.atomic
def remove(photo: EntryPhoto, member: MemberProfile) -> None:
    """For good, with its files: the candidate or a parent, whoever added it, and admins."""
    entry = photo.registration
    admin = can_post_notice(member, entry.category.module.festival_id)
    if not (admin or photo.added_by_id == member.pk or _own(member, entry)):
        raise PhotoError("forbidden", 403)
    record(member, "photo.remove", "entry_photo", photo.pk, entry.display_name)
    photo.delete()


def move_all(source: EventRegistration, target: EventRegistration) -> None:
    """Two entries become one: its photos, the news about it and a stop go along."""
    EntryPhoto.objects.filter(registration=source).update(registration=target)
    NewsPost.objects.filter(entry=source).update(entry=target)
    if not PhotoStop.objects.filter(registration=target).exists():
        PhotoStop.objects.filter(registration=source).update(registration=target)


# ---- Admins ------------------------------------------------------------------------------------


@transaction.atomic
def decide(
    photo_id: UUID, decision: str, admin: MemberProfile, to_entry: UUID | None = None
) -> None:
    photo = EntryPhoto.objects.select_for_update().filter(pk=photo_id).first()
    if photo is None:
        raise PhotoError("not_found", 404)
    entry = photo.registration
    if decision == "MOVE":
        if to_entry is None:
            raise PhotoError("entry_gone", 404)
        photo.registration = find_entry(entry.category.module.festival, to_entry)
    else:
        photo.state = State.SHOWN if decision == "SHOW" else State.HIDDEN
        photo.checked = photo.checked or decision == "SHOW"
        photo.reported_at = None
    photo.decided_by, photo.decided_at = admin, timezone.now()
    photo.save()
    changes = {"to": photo.registration.display_name} if decision == "MOVE" else None
    record(
        admin,
        f"photo.{decision.lower()}",
        "entry_photo",
        photo.pk,
        entry.display_name,
        changes,
    )


@transaction.atomic
def set_stop(
    festival: Festival, kind: str, target_id: UUID | None, on: bool, admin: MemberProfile
) -> None:
    """Switch adding off, or on again: for the event, a programme, an entry or one person."""
    field, label = "", festival.title or festival.title_hi
    if kind != "EVENT":
        field = {"PROGRAMME": "category", "ENTRY": "registration", "PERSON": "member"}[kind]
        target: Any
        if kind == "PROGRAMME":
            target = EventCategory.objects.select_related("module").filter(
                pk=target_id, module__festival=festival
            )
        elif kind == "ENTRY":
            target = EventRegistration.objects.filter(
                pk=target_id, category__module__festival=festival
            )
        else:
            # Only somebody who added photos here: the answer names them.
            here = EntryPhoto.objects.filter(**{EVENT: festival}).values("added_by")
            target = MemberProfile.objects.filter(pk=target_id, pk__in=here)
            if not on:
                target = MemberProfile.objects.filter(pk=target_id)
        found = target.first()
        if found is None:
            raise PhotoError("not_found", 404)
        if kind == "PROGRAMME":
            label = f"{found.module.name or found.module.name_hi}, {found.name or found.name_hi}"
        else:
            label = found.display_name if kind == "ENTRY" else found.full_name
        where: dict[str, Any] = {field: found}
    else:
        where = {"category": None, "registration": None, "member": None}
    if on:
        _, changed = PhotoStop.objects.get_or_create(
            festival=festival, **where, defaults={"stopped_by": admin}
        )
    else:
        changed = bool(PhotoStop.objects.filter(festival=festival, **where).delete()[0])
    if changed:
        action = "photo.stop" if on else "photo.allow"
        record(admin, action, "festival", festival.pk, label, {"kind": kind})


def desk(festival: Festival) -> dict[str, Any]:
    """For the admins: what was reported or hidden, and where nobody may add photos."""
    groups = groups_with_entries(festival)
    waiting = reported(festival).order_by("reported_at")
    hidden = _with_event().filter(**{EVENT: festival}, state=State.HIDDEN, reported_at__isnull=True)
    stops = list(
        PhotoStop.objects.filter(festival=festival).select_related("registration__member", "member")
    )
    counts = dict(
        EntryPhoto.objects.filter(**{EVENT: festival})
        .values_list("registration__category")
        .annotate(n=Count("pk"))
        .order_by()
    )
    off = {s.category_id for s in stops if s.category_id}
    programmes = [
        {"id": c.pk, **programme(c, groups), "stopped": c.pk in off, "photos": counts.get(c.pk, 0)}
        for c in EventCategory.objects.filter(module__festival=festival)
        .select_related("module")
        .order_by("module__display_order", "module__name", "name")
        # Nobody is entered in the others, so there is nothing to switch.
        if c.is_stage and (c.pk in groups.get(c.module_id, set()) or c.pk in off or c.pk in counts)
    ]
    whole = any(not (s.category_id or s.registration_id or s.member_id) for s in stops)
    return {
        "event_title": festival.title,
        "event_title_hi": festival.title_hi,
        "stopped": whole,
        "programmes": programmes,
        "reported": [_desk_row(p, groups) for p in waiting],
        "hidden": [_desk_row(p, groups) for p in hidden.order_by("-decided_at")[:HIDDEN_ROWS]],
        "people": [
            {"id": s.member_id, "name": s.member.full_name, "name_hi": s.member.full_name_hi}
            for s in stops
            if s.member is not None
        ],
        "entries": [
            {"id": s.registration_id, **both_names(s.registration)}
            for s in stops
            if s.registration is not None
        ],
    }


def _desk_row(photo: EntryPhoto, groups: dict[UUID, set[UUID]]) -> dict[str, Any]:
    entry = photo.registration
    return {
        "id": photo.pk,
        "entry_id": entry.pk,
        **both_names(entry),
        **programme(entry.category, groups),
        "added_by": photo.added_by.full_name if photo.added_by else "",
        "added_by_id": photo.added_by_id,
        "is_shown": photo.state == State.SHOWN,
        "created_at": photo.created_at,
    }


def choices(festival: Festival) -> list[dict[str, Any]]:
    """Whom somebody can choose after scanning the code of the event: the entries of all stage
    programmes. Names, numbers and programmes are public anyway."""
    order = ("category__module__display_order", "category__module__name", "category__name")
    counts = dict(
        shown()
        .filter(**{EVENT: festival})
        .values_list("registration")
        .annotate(n=Count("pk"))
        .order_by()
    )
    groups = groups_with_entries(festival)
    found = []
    for entry in entries(festival).order_by(*order, "created_at"):
        if not entry.category.is_stage:
            continue
        number = page_number(entry)
        if not number:
            continue  # Without a number there is no page to open.
        found.append(
            {
                "entry_id": entry.pk,
                "game_id": entry.category.module_id,
                **both_names(entry),
                **programme(entry.category, groups),
                "number": number,
                "photos": counts.get(entry.pk, 0),
            }
        )
    return found
