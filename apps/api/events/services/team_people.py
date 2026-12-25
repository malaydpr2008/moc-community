"""The person behind a place in a pair or team."""

from __future__ import annotations

from django.utils import timezone

from accounts.models import MemberProfile
from accounts.services.guests import create_guest_profile
from events.models import EventCategory, EventRegistration, Team, TeamMember


def _between(entry_type: str) -> str:
    return " & " if entry_type == EventCategory.EntryType.DOUBLES else ", "


def as_in_name(team: Team, players: list[TeamMember], entry_type: str) -> list[TeamMember]:
    """The players in the order in which the name of the team tells them, others after them by the
    alphabet. The database gives them in no fixed order."""
    told = team.name.split(_between(entry_type))

    def place(player: TeamMember) -> int:
        name = player.display_name
        if name in told:
            return told.index(name)
        # A name of 120 characters may end in the middle of a player.
        return len(told) - (1 if told[-1] and name.startswith(told[-1]) else 0)

    return sorted(players, key=lambda player: (place(player), player.display_name))


def has_own_name(team: Team, players: list[TeamMember], entry_type: str) -> bool:
    """Whether the team has a name of its own. Pairs, and teams called "A, B, C", are named after
    their players."""
    if entry_type == EventCategory.EntryType.DOUBLES or not team.name:
        return False
    names = [p.display_name for p in as_in_name(team, players, entry_type) if p.display_name]
    return team.name != ", ".join(names)[:120]


def team_label_hi(team: Team, players: list[TeamMember], entry_type: str) -> str:
    """The name in Hindi: the team's own, else the players' names if it is named after them."""
    if team.name_hi:
        return team.name_hi
    if has_own_name(team, players, entry_type):
        return team.name
    names = _between(entry_type).join(
        (p.member.full_name_hi or p.member.full_name) if p.member is not None else p.guest_name
        for p in as_in_name(team, players, entry_type)
        if p.display_name
    )
    return names or team.name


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
