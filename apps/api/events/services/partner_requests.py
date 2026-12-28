"""Somebody asked for a partner, and now there is a pair: the request is answered."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any
from uuid import UUID

from django.utils import timezone

from accounts.models import MemberProfile
from accounts.services.name_match import similar
from core.history import record
from events.models import EventRegistration, RegistrationEditSuggestion

PARTNER_KEYS = frozenset({"partner_name", "partner_registration_id", "needs_partner"})


def _asked_for(
    changes: dict[str, Any], partner: MemberProfile | None, entry: EventRegistration
) -> bool:
    if str(changes.get("partner_registration_id") or "") == str(entry.pk):
        return True
    wish = str(changes.get("partner_name") or "")
    names = (partner.full_name, partner.full_name_hi) if partner is not None else ()
    return bool(wish) and any(similar(wish, name) for name in names if name)


def settle_partner_requests(
    singles: Sequence[EventRegistration],
    pair: EventRegistration,
    *,
    actor: MemberProfile,
    answered_id: UUID | str | None = None,
) -> None:
    """Call it before the two single entries are deleted, or their requests lose their entry.

    A request that asked for this partner is approved. What else it asks for still waits. One that
    asked for somebody else waits too: staff decide about it.
    """
    single_of = {single.pk: single for single in singles}
    other_of = {singles[0].pk: singles[1], singles[1].pk: singles[0]}
    for asked in RegistrationEditSuggestion.objects.select_for_update(of=("self",)).filter(
        registration__in=singles
    ):
        single, other = single_of[asked.registration_id], other_of[asked.registration_id]
        asked.registration = pair
        # A pair is two people, so a name to correct must say whose it is.
        asked.target_member_id = asked.target_member_id or single.member_id
        changes = dict(asked.proposed_changes or {})
        if (
            asked.status == RegistrationEditSuggestion.Status.PENDING
            and not changes.get("withdraw")
            and PARTNER_KEYS & changes.keys()
            and (str(asked.pk) == str(answered_id) or _asked_for(changes, other.member, other))
        ):
            rest = {key: value for key, value in changes.items() if key not in PARTNER_KEYS}
            if rest:
                asked.proposed_changes = rest
            else:
                asked.status = RegistrationEditSuggestion.Status.APPROVED
                asked.reviewed_by = actor
                asked.reviewed_at = timezone.now()
                record(
                    actor,
                    "event.edit_suggestion.approved",
                    "edit_suggestion",
                    asked.pk,
                    asked.reference_code,
                    {
                        "reference_code": asked.reference_code,
                        "registration_id": str(pair.pk),
                        "pair_combined": True,
                    },
                )
        asked.save()
