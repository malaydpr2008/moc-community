"""Every entry of one event, loaded once, so a list does not query per person."""

from __future__ import annotations

from uuid import UUID

from events.models import EventCategory, EventRegistration, Festival, RegistrationRequest
from events.services.caps import ACTIVE_STATUSES


class EntryBook:
    """The active entries of one event, and which of them each person is in."""

    def __init__(self, festival: Festival) -> None:
        self.festival = festival
        self.regs = list(
            EventRegistration.objects.filter(
                category__module__festival=festival, status__in=ACTIVE_STATUSES
            )
            .select_related("category__module", "member", "team")
            .prefetch_related("team__members__member")
            .distinct()
        )
        self.of_member: dict[UUID, list[EventRegistration]] = {}
        for reg in self.regs:
            if reg.member_id is not None:
                self.of_member.setdefault(reg.member_id, []).append(reg)
            elif reg.team is not None:
                for place in reg.team.members.all():
                    if place.member_id is not None:
                        self.of_member.setdefault(place.member_id, []).append(reg)


def request_categories(req: RegistrationRequest) -> list[EventCategory]:
    ids = [i.get("category_id") for i in req.items or [] if isinstance(i, dict)]
    return list(
        EventCategory.objects.filter(module__festival=req.festival, id__in=[i for i in ids if i])
        .select_related("module")
        .order_by("module__display_order", "module__name", "created_at")
    )
