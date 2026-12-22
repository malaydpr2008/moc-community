"""Spec 034: a person and the children linked to them."""

from __future__ import annotations

from accounts.models import GuardianLink, MemberProfile


def people_of_account(account: MemberProfile) -> list[tuple[MemberProfile, GuardianLink | None]]:
    """The signed-in person first, then their linked children."""
    links = (
        GuardianLink.objects.filter(guardian=account, child__deleted_at__isnull=True)
        .select_related("child")
        .order_by("child__full_name")
    )
    return [(account, None), *((link.child, link) for link in links)]
