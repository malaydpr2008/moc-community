"""Spec 033 FR-024: remember what an uploaded sheet added, and take it back when it was wrong."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any
from uuid import UUID

from django.db import transaction
from django.db.models import F
from django.utils import timezone

from accounts.models import MemberProfile, RoleAssignment
from core.history import record
from events.models import (
    CategoryPodium,
    DirectPodiumHeat,
    Draw,
    EntryPaymentStatus,
    EventRegistration,
    Festival,
    Match,
    PaymentReceipt,
    PaymentReceiptTarget,
    PerformanceEntry,
    RegistrationImport,
    Team,
    TeamMember,
)

SHOWN = 10
WITHDRAWN = EventRegistration.Status.WITHDRAWN


@dataclass
class AddedByImport:
    """Filled in where each thing is made, so a sign-up at the same moment is never included."""

    entries: list[UUID] = field(default_factory=list)
    revived: list[UUID] = field(default_factory=list)
    players: list[UUID] = field(default_factory=list)
    people: list[UUID] = field(default_factory=list)
    # Single entry → the status it had before it was withdrawn, and the new pair it went into.
    status_before: dict[UUID, str] = field(default_factory=dict)
    pair_of: dict[UUID, UUID] = field(default_factory=dict)

    def save(
        self, festival: Festival, *, actor: MemberProfile | None, file_name: str
    ) -> RegistrationImport | None:
        if not (self.entries or self.revived or self.players or self.people):
            return None
        new = set(self.entries)
        pair_of = {k: v for k, v in self.pair_of.items() if k not in new}
        versions = dict(
            EventRegistration.objects.filter(
                pk__in=[*self.entries, *self.revived, *pair_of]
            ).values_list("pk", "version")
        )

        def seen(ids: Any) -> list[dict[str, Any]]:
            return [{"id": str(i), "version": versions[i]} for i in ids if i in versions]

        return RegistrationImport.objects.create(
            festival=festival,
            file_name=file_name[:120],
            made_by=actor,
            entries=seen(self.entries),
            revived=seen(i for i in dict.fromkeys(self.revived) if i not in new),
            replaced=[
                {**row, "status": self.status_before[UUID(row["id"])], "pair": str(pair_of[k])}
                for k in pair_of
                for row in seen([k])
            ],
            players=[str(i) for i in self.players],
            people=[str(i) for i in self.people],
        )


class _InUse:
    """Everything that makes an entry unsafe to take back, read once for the whole event."""

    def __init__(self, festival: Festival) -> None:
        paid = EntryPaymentStatus.objects.filter(
            festival=festival,
            status__in=(EntryPaymentStatus.Status.PENDING, EntryPaymentStatus.Status.VERIFIED),
        ).values_list("registration_id", "member_id", "module_id")
        sent = PaymentReceiptTarget.objects.filter(
            receipt__festival=festival,
            receipt__status__in=(PaymentReceipt.Status.PENDING, PaymentReceipt.Status.VERIFIED),
        ).values_list("registration_id", "member_id", "module_id")
        self.paid_entries: set[UUID] = set()
        self.paid_places: set[tuple[UUID, UUID]] = set()
        for reg_id, member_id, module_id in [*paid, *sent]:
            if reg_id is not None:
                self.paid_entries.add(reg_id)
            elif member_id is not None and module_id is not None:
                self.paid_places.add((member_id, module_id))

        self.drawn: set[UUID] = set()
        for sides in Match.objects.filter(category__module__festival=festival).values_list(
            "side_a_registration_id", "side_b_registration_id", "winner_registration_id"
        ):
            self.drawn.update(s for s in sides if s is not None)
        for slots in Draw.objects.filter(
            category__module__festival=festival, state=Draw.State.LOCKED
        ).values_list("slots", flat=True):
            self.drawn.update(UUID(str(s)) for s in slots or [] if s)

        self.placed: set[UUID] = {
            *PerformanceEntry.objects.filter(category__module__festival=festival).values_list(
                "registration_id", flat=True
            ),
            *CategoryPodium.objects.filter(category__module__festival=festival).values_list(
                "registration_id", flat=True
            ),
        }
        for ids in DirectPodiumHeat.objects.filter(category__module__festival=festival).values_list(
            "participant_registration_ids", flat=True
        ):
            self.placed.update(UUID(str(i)) for i in ids or [])

    def why(self, reg: EventRegistration, members: list[UUID]) -> str:
        module_id = reg.category.module_id
        if reg.pk in self.paid_entries or any((m, module_id) in self.paid_places for m in members):
            return "paid"
        if reg.pk in self.drawn:
            return "drawn"
        if reg.pk in self.placed:
            return "placed"
        return ""


def _members_of(reg: EventRegistration) -> list[UUID]:
    if reg.member_id is not None:
        return [reg.member_id]
    if reg.team is None:
        return []
    return [p.member_id for p in reg.team.members.all() if p.member_id is not None]


def _set_status(reg: EventRegistration, status: str) -> None:
    now = timezone.now().isoformat()
    reg.status = status
    reg.field_updated_at = {**(reg.field_updated_at or {}), "status": now}
    reg.version += 1
    reg.save(update_fields=["status", "field_updated_at", "version", "updated_at"])


def _remove(regs: list[EventRegistration], draws: list[Draw]) -> None:
    """Like ``draws.remove_registration`` for many at once; the caller checked they are free."""
    ids = {str(r.pk) for r in regs}
    for draw in draws:
        if draw.state == Draw.State.DRAFT and ids.intersection(draw.slots or []):
            draw.slots = [None if s in ids else s for s in draw.slots]
            draw.version += 1
            draw.save(update_fields=["slots", "version", "updated_at"])
    EventRegistration.objects.filter(pk__in=[r.pk for r in regs]).delete()
    teams = {r.team_id for r in regs if r.team_id is not None}
    teams -= set(EventRegistration.objects.filter(team__in=teams).values_list("team", flat=True))
    Team.objects.filter(pk__in=teams).delete()


def recent_imports(festival: Festival) -> list[dict[str, Any]]:
    rows = festival.registration_imports.select_related("made_by")[:SHOWN]
    return [
        {
            "id": r.id,
            "file_name": r.file_name,
            "made_at": r.made_at,
            "made_by": r.made_by.full_name if r.made_by is not None else "",
            "entries": len(r.entries) + len(r.revived) + len(r.players),
            "people": len(r.people),
            "undone_at": r.undone_at,
        }
        for r in rows
    ]


@transaction.atomic
def undo_import(
    festival: Festival, import_id: UUID, *, actor: MemberProfile | None
) -> dict[str, Any]:
    """Take back what the sheet added. Anything already used since then stays, with the reason."""
    log = RegistrationImport.objects.select_for_update().get(pk=import_id, festival=festival)
    # Held to the end, so no draw can be locked with an entry that is being taken back.
    draws = list(Draw.objects.select_for_update().filter(category__module__festival=festival))
    in_use = _InUse(festival)
    regs = {
        str(r.pk): r
        for r in EventRegistration.objects.select_for_update(of=("self",))
        .filter(pk__in=[row["id"] for row in [*log.entries, *log.revived, *log.replaced]])
        .select_related("category__module__festival", "member", "team")
        .prefetch_related("team__members")
    }
    kept: list[dict[str, str]] = []
    removed = 0

    def keep(name: str, reg: EventRegistration, reason: str) -> None:
        module, group = reg.category.module, reg.category
        kept.append(
            {
                "name": name,
                "game": module.name,
                "game_hi": module.name_hi,
                "group": group.name,
                "group_hi": group.name_hi,
                "reason": reason,
            }
        )

    left_entries, gone = [], set()
    going: list[EventRegistration] = []
    for row in log.entries:
        reg = regs.get(row["id"])
        if reg is None:
            gone.add(row["id"])
            continue
        reason = in_use.why(reg, _members_of(reg))
        if not reason and reg.version != row["version"]:
            reason = "changed"
        if reason:
            keep(reg.display_name, reg, reason)
            left_entries.append(row)
        else:
            gone.add(row["id"])
            going.append(reg)
            removed += 1
    _remove(going, draws)

    left_revived = []
    for row in log.revived:
        reg = regs.get(row["id"])
        if reg is None or reg.status == WITHDRAWN:
            continue
        reason = in_use.why(reg, _members_of(reg))
        if not reason and reg.version != row["version"]:
            reason = "changed"
        if reason:
            keep(reg.display_name, reg, reason)
            left_revived.append(row)
        else:
            _set_status(reg, WITHDRAWN)
            removed += 1

    restored, left_replaced = 0, []
    for row in log.replaced:
        reg = regs.get(row["id"])
        if row["pair"] not in gone:
            left_replaced.append(row)
        elif reg is not None and reg.status == WITHDRAWN and reg.version == row["version"]:
            _set_status(reg, row["status"])
            restored += 1

    left_players = []
    places = TeamMember.objects.filter(pk__in=log.players).select_related("member", "team")
    for place in places:
        entries = list(
            EventRegistration.objects.filter(team=place.team).select_related("category__module")
        )
        used = next(
            (
                (reg, why)
                for reg in entries
                if (why := in_use.why(reg, [place.member_id] if place.member_id else []))
            ),
            None,
        )
        if used is not None:
            keep(place.member.full_name if place.member else place.guest_name, *used)
            left_players.append(str(place.pk))
            continue
        if place.team.captain_member_id == place.member_id:
            place.team.captain_member = None
            place.team.save(update_fields=["captain_member"])
        place.delete()
        for reg in entries:
            reg.version += 1
            reg.save(update_fields=["version", "updated_at"])
        removed += 1

    busy = {
        *EventRegistration.objects.filter(member__in=log.people).values_list("member", flat=True),
        *TeamMember.objects.filter(member__in=log.people).values_list("member", flat=True),
        *RoleAssignment.objects.filter(member__in=log.people).values_list("member", flat=True),
        *EntryPaymentStatus.objects.filter(member__in=log.people)
        .exclude(status=EntryPaymentStatus.Status.UNVERIFIED)
        .values_list("member", flat=True),
        *PaymentReceiptTarget.objects.filter(member__in=log.people).values_list(
            "member", flat=True
        ),
    }
    cards = MemberProfile.objects.filter(
        pk__in=log.people, deleted_at__isnull=True, is_guest_profile=True, user__isnull=True
    )
    left_people = [str(pk) for pk in cards.filter(pk__in=busy).values_list("pk", flat=True)]
    now = timezone.now()
    people_removed = cards.exclude(pk__in=busy).update(
        deleted_at=now, claim_code=None, version=F("version") + 1, updated_at=now
    )

    log.entries, log.revived, log.replaced = left_entries, left_revived, left_replaced
    log.players, log.people = left_players, left_people
    log.undone_by, log.undone_at = actor, timezone.now()
    log.save()
    result = {
        "removed": removed,
        "people_removed": people_removed,
        "restored": restored,
        "kept": kept,
    }
    record(
        actor,
        "festival.registrations_import_undone",
        "festival",
        festival.pk,
        festival.display_title,
        {**result, "kept": len(kept)},
    )
    return result
