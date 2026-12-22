"""For the profile page: what the signed-in person and their linked children are entered in."""

from __future__ import annotations

from datetime import date
from typing import Any

from django.db.models import Q

from accounts.models import MemberProfile, community_today
from accounts.services.family import people_of_account
from accounts.services.person_numbers import person_number
from events.models import ActivityModule, EventRegistration, Festival, RegistrationRequest
from events.services.caps import ACTIVE_STATUSES
from events.services.entry_book import request_categories


def _soonest_first(start: date | None) -> tuple[bool, int]:
    """The next event first, finished ones last."""
    if start is None:
        return (True, 0)
    days = (start - community_today()).days
    return (days < -30, abs(days))


def _events_of(member: MemberProfile) -> list[dict[str, Any]]:
    shown = Q(is_casual_bucket=False, is_published=True)
    festivals: dict[Any, Festival] = {}
    games: dict[Any, dict[Any, tuple[ActivityModule, bool]]] = {}

    regs = (
        EventRegistration.objects.filter(status__in=ACTIVE_STATUSES)
        .filter(Q(member=member) | Q(team__members__member=member))
        .select_related("category__module__festival")
        .order_by("category__module__display_order", "category__module__name")
        .distinct()
    )
    entered = [(r.category.module.festival, r.category.module, False) for r in regs]
    # Sign-ups this person sent while signed in that staff have not looked at yet.
    requests = (
        RegistrationRequest.objects.filter(
            matched_member=member, status=RegistrationRequest.Status.WAITING
        )
        .exclude(request_type=RegistrationRequest.RequestType.CORRECTION)
        .select_related("festival")
        .order_by("created_at")
    )
    entered += [(r.festival, c.module, True) for r in requests for c in request_categories(r)]
    visible = set(
        Festival.objects.filter(shown, pk__in={f.pk for f, _, _ in entered}).values_list(
            "pk", flat=True
        )
    )
    for festival, module, waiting in entered:
        if festival.pk in visible:
            festivals[festival.pk] = festival
            games.setdefault(festival.pk, {}).setdefault(module.pk, (module, waiting))

    return [
        {
            "slug": f.slug,
            "title": f.title,
            "title_hi": f.title_hi,
            "start_date": f.start_date,
            "on_list": any(not waiting for _, waiting in games[f.pk].values()),
            "games": [
                {"name": m.name, "name_hi": m.name_hi, "waiting": waiting}
                for m, waiting in games[f.pk].values()
            ],
        }
        for f in sorted(festivals.values(), key=lambda f: _soonest_first(f.start_date))
    ]


def family_entries(account: MemberProfile) -> list[dict[str, Any]]:
    return [
        {
            "member_id": member.id,
            "person_number": person_number(member),
            "name": member.full_name,
            "name_hi": member.full_name_hi or "",
            "link_id": link.id if link is not None else None,
            "events": _events_of(member),
        }
        for member, link in people_of_account(account)
    ]
