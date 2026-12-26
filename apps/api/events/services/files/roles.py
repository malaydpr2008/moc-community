"""Spec 076: captain, vice-captain and the other roles of a team, and who is no player at all: the
same for files that come in and files that go out."""

from __future__ import annotations

from typing import Any

from core.files import clean
from events.models import Team, TeamMember
from events.services.files import words

# A team without a page of its own still has these two.
TWO_ROLES: list[dict[str, Any]] = [
    {"code": "captain", "en": words.ROLE["captain"][0], "hi": words.ROLE["captain"][1]},
    {
        "code": "vice_captain",
        "en": words.ROLE["vice_captain"][0],
        "hi": words.ROLE["vice_captain"][1],
    },
]
for _role in TWO_ROLES:
    _role["one"] = True


# A card with one of these is a person, also when the team has the same name.
_OF_A_PERSON = (
    "user_id",
    "phone",
    "email",
    "village_unit",
    "gender",
    "approx_age",
    "date_of_birth",
    "father_or_spouse_name",
)


def is_the_team(place: TeamMember, team: Team) -> bool:
    """A team that somebody added with one tap has its own name as its only player."""
    if words.tight(place.display_name) not in {words.tight(team.name), words.tight(team.name_hi)}:
        return False
    return place.member is None or not any(getattr(place.member, f) for f in _OF_A_PERSON)


def roles_in(team: Team) -> list[dict[str, Any]]:
    page = team.lasting_team
    return (page.game.roles if page is not None else None) or TWO_ROLES


def captain_code(roles: list[dict[str, Any]]) -> str:
    """The first role that only one player can have."""
    return next((r["code"] for r in roles if r.get("one")), "")


def codes_of(place: TeamMember, team: Team, roles: list[dict[str, Any]]) -> list[str]:
    codes = list(place.roles or [])
    first = captain_code(roles)
    led = place.member_id is not None and place.member_id == team.captain_member_id
    if first and led and first not in codes:
        codes.insert(0, first)
    return codes


def role_name(roles: list[dict[str, Any]], code: str, lang: str) -> str:
    role = next((r for r in roles if r.get("code") == code), {})
    first, second = ("hi", "en") if lang == "hi" else ("en", "hi")
    return clean(role.get(first) or role.get(second) or code)
