"""The person behind a place in a pair or team."""

from __future__ import annotations

from django.utils import timezone

from accounts.models import MemberProfile
from accounts.services.guests import create_guest_profile
from events.models import EventRegistration, TeamMember


def profile_for_team_member(team_member: TeamMember) -> MemberProfile:
    """A partner known only by name gets a card the first time one is needed.

    They can claim it later with "It's Me", like any other guest.
    """
    place = TeamMember.objects.select_for_update().get(pk=team_member.pk)
    if place.member_id is None:
        place.member = create_guest_profile(full_name=place.guest_name)
        place.guest_name = ""
        place.save(update_fields=["member", "guest_name"])
        # Phones keep a copy of the entry: make them fetch it again.
        EventRegistration.objects.filter(team_id=place.team_id).update(updated_at=timezone.now())
    team_member.member = place.member
    team_member.guest_name = place.guest_name
    return MemberProfile.objects.get(pk=place.member_id)
