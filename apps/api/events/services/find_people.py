"""Find a member by name or village for staff who may not see private details: only what other
people see too comes back (constitution II)."""

from __future__ import annotations

from django.db.models import Q

from accounts.models import MemberProfile

LIMIT = 12


def find(search: str, *, signed_in: bool = False) -> list[MemberProfile]:
    words = search.split()[:4]
    if len("".join(words)) < 2:
        return []
    people = MemberProfile.objects.filter(deleted_at__isnull=True)
    if signed_in:
        people = people.filter(user__isnull=False)
    for word in words:
        people = people.filter(
            Q(full_name__icontains=word)
            | Q(full_name_hi__icontains=word)
            | Q(village_unit__icontains=word)
            | Q(village_unit_hi__icontains=word)
        )
    return list(people.order_by("full_name", "pk")[:LIMIT])
