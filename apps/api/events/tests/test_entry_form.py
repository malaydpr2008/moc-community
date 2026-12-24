"""Spec 070: correct an entry where it stands. Spec 069: when the schedule is offered."""

import pytest

from accounts.models import MemberProfile, RoleAssignment
from core.models import HistoryEntry
from events.models import (
    ActivityModule,
    EventCategory,
    EventRegistration,
    Festival,
    Match,
    Team,
    TeamMember,
)
from events.services.current import sections_of
from events.tests.test_site_layout import _client, _days, _member

SECRET = "+919811122233"


@pytest.fixture
def env(db):  # noqa: ANN001, ANN201
    user, _ = _member("boss@x.test", "Boss", RoleAssignment.Role.ADMIN)
    fest = Festival.objects.create(
        title="Fair", slug="fair", start_date=_days(0), end_date=_days(1), is_published=True
    )
    game = ActivityModule.objects.create(festival=fest, name="Net", template_type="SETS_POINTS")
    group = EventCategory.objects.create(module=game, name="Men", entry_type="SOLO")
    guest = MemberProfile.objects.create(full_name="Ravi Guest", is_guest_profile=True)
    entry = EventRegistration.objects.create(category=group, member=guest)
    return fest, group, guest, entry, _client(user)


def _url(fest, entry) -> str:  # noqa: ANN001
    return f"/api/v1/festivals/{fest.slug}/participant-sheet/{entry.pk}/direct-edit/"


def test_the_village_and_phone_of_a_guest_are_added_in_place(env):  # noqa: ANN001
    fest, group, guest, entry, boss = env
    res = boss.get(_url(fest, entry))
    assert res["Cache-Control"] == "private, no-store"
    person = res.json()["people"][0]
    assert person["full_name"] == "Ravi Guest" and person["is_guest"] is True
    body = {
        "target_member_id": person["member_id"],
        "village_unit": "Hill Side",
        "phone": SECRET,
        "notes": "comes at 10",
        "shown": {"village_unit": "", "phone": "", "notes": ""},
    }
    assert boss.patch(_url(fest, entry), body, format="json").status_code == 200
    guest.refresh_from_db()
    entry.refresh_from_db()
    assert (guest.village_unit, guest.phone, entry.notes) == ("Hill Side", SECRET, "comes at 10")
    # Visitors read the village and nothing else, and the history keeps no phone number.
    public = _client().get(f"/api/v1/categories/{group.pk}/").content.decode()
    assert "Hill Side" in public and SECRET not in public and "comes at 10" not in public
    said = " ".join(str(h.changes) for h in HistoryEntry.objects.all())
    assert SECRET not in said


def test_what_somebody_else_changed_is_not_replaced(env):  # noqa: ANN001
    fest, _, guest, entry, boss = env
    MemberProfile.objects.filter(pk=guest.pk).update(village_unit="Lake Side")
    body = {"village_unit": "Hill Side", "shown": {"village_unit": ""}}
    res = boss.patch(_url(fest, entry), body, format="json")
    assert res.status_code == 409 and res.json()["code"] == "changed_meanwhile"
    guest.refresh_from_db()
    assert guest.village_unit == "Lake Side"


def test_a_partner_known_only_by_name_gets_a_village(env):  # noqa: ANN001
    fest, group, guest, _, boss = env
    pairs = EventCategory.objects.create(module=group.module, name="Pairs", entry_type="DOUBLES")
    team = Team.objects.create(category=pairs, name="Ravi & Mina")
    TeamMember.objects.create(team=team, member=guest)
    place = TeamMember.objects.create(team=team, guest_name="Mina")
    entry = EventRegistration.objects.create(category=pairs, team=team)
    people = boss.get(_url(fest, entry)).json()["people"]
    mina = next(p for p in people if p["full_name"] == "Mina")
    assert mina["member_id"] is None and mina["approx_age"] is None
    body = {
        "target_team_member_id": mina["team_member_id"],
        "village_unit": "Hill Side",
        "shown": {"village_unit": ""},
    }
    assert boss.patch(_url(fest, entry), body, format="json").status_code == 200
    place.refresh_from_db()
    assert (place.member.full_name, place.member.village_unit) == ("Mina", "Hill Side")
    guest.refresh_from_db()
    assert guest.village_unit == ""


def test_only_site_admins_open_the_form(env):  # noqa: ANN001
    fest, _, guest, entry, _ = env
    MemberProfile.objects.filter(pk=guest.pk).update(phone=SECRET)
    user, member = _member("lead@x.test", "Lead")
    RoleAssignment.objects.create(
        member=member,
        role=RoleAssignment.Role.EVENT_ADMIN,
        scope_festival_id=fest.pk,
    )
    for client in (_client(), _client(user)):
        res = client.get(_url(fest, entry))
        assert res.status_code in (401, 403) and SECRET not in res.content.decode()
        res = client.patch(_url(fest, entry), {"village_unit": "X"}, format="json")
        assert res.status_code in (401, 403)


def test_the_schedule_is_offered_as_soon_as_there_are_matches(env):  # noqa: ANN001
    fest, group, _, _, _ = env
    assert sections_of(fest)["schedule"] is False
    match = Match.objects.create(category=group, score_payload={"bye": True})
    assert sections_of(fest)["schedule"] is False
    Match.objects.filter(pk=match.pk).update(score_payload={})
    assert sections_of(fest)["schedule"] is True
