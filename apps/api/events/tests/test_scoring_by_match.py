"""Spec 058, ADR 0021: scoring is a right for one match, and only an admin gives it."""

from __future__ import annotations

import importlib
from typing import Any

import pytest
from django.apps import apps
from rest_framework.test import APIClient

from accounts.models import MemberProfile, RoleAssignment
from accounts.tests.test_member_register import _person
from core.models import HistoryEntry
from events import models as m
from events.services import scoring_jobs
from events.tests.control_client import (
    act,
    code_of,
    make_entries,
    make_game,
    won,
)
from events.tests.match_saving import save_match
from events.tests.test_scoring_jobs import (  # noqa: F401
    BASE,
    boss,
    event,
    games,
    give,
    open_jobs,
    volunteer,
)

pytestmark = pytest.mark.django_db
Role = RoleAssignment.Role
WIN = won("A")


@pytest.fixture
def race(event: m.Festival) -> m.EventCategory:  # noqa: F811
    found = m.EventCategory.objects.create(
        module=make_game(event, "Run"), name="Open", format="DIRECT_PODIUM"
    )
    make_entries(found, 3)
    return found


def test_a_scorer_starts_and_ends_only_their_match(event, games, boss) -> None:  # noqa: ANN001, F811
    one, two = games["one"], games["two"]
    phone, ravi = volunteer(event, "Ravi")
    assert code_of(act(phone, "START", one)) == "forbidden"
    assert give(boss[0], one, ravi).status_code == 200
    assert code_of(act(phone, "START", two)) == "forbidden"
    assert code_of(act(phone, "START", one)) == "APPLIED"
    done = {"status": "COMPLETED", "winner_side": "A"}
    assert save_match(phone, two.pk, done).status_code == 403
    assert code_of(act(phone, "RESULT", two, **WIN)) == "forbidden"
    assert code_of(act(phone, "RESULT", one, **WIN)) == "APPLIED"


def test_the_scorer_of_one_race_does_all_of_it(event, race, boss) -> None:  # noqa: ANN001, F811
    phone, ravi = volunteer(event, "Ravi")
    stranger, _ = volunteer(event, "Sita")
    other = m.EventCategory.objects.create(module=race.module, name="Women", format="DIRECT_PODIUM")
    make_entries(other, 2)
    entries = [str(r.pk) for r in race.registrations.all()]
    heats, podium = (f"/api/v1/categories/{race.pk}/{x}/" for x in ("heats", "podium"))
    heat = {"action": "create", "round_number": 1, "participant_registration_ids": entries}

    assert code_of(act(phone, "START", race.module)) == "forbidden"
    assert give(boss[0], race, ravi).status_code == 200
    # A race starts with its game, so the tap names the game.
    started = act(phone, "START", race.module)
    assert code_of(started) == "APPLIED"
    assert code_of(act(stranger, "START", race.module)) == "forbidden"

    made = phone.post(heats, heat, format="json")
    assert made.status_code == 201, made.content
    pk = made.json()["heats"][0]["id"]
    url = f"/api/v1/podium-heats/{pk}/"
    assert phone.patch(url, {"notes": "Lane 2 late"}, format="json").status_code == 200
    assert [h["id"] for h in phone.get("/api/v1/sync/pull/").json()["podium_heats"]] == [pk]
    assert stranger.get("/api/v1/sync/pull/").json()["podium_heats"] == []
    bundle = "/api/v1/festivals/fair/offline-bundle/"
    assert len(phone.get(bundle).json()["podium_heats"]) == 1
    assert stranger.get(bundle).json()["podium_heats"] == []
    for client, page in (
        (stranger, heats),
        (stranger, podium),
        (phone, f"/api/v1/categories/{other.pk}/heats/"),
    ):
        assert client.get(page).status_code == 403

    body = {"places": [{"rank": 1, "registration_id": entries[0]}], "publish": True}
    assert phone.put(podium, body, format="json").status_code == 200
    assert open_jobs(race) == []
    assert phone.put(podium, body, format="json").status_code == 403
    assert phone.delete(podium).status_code == 403


def test_only_admins_read_who_scores_and_who_asks(
    event,  # noqa: ANN001, F811
    games,  # noqa: ANN001, F811
    boss,  # noqa: ANN001, F811
) -> None:
    phone, ravi = volunteer(event, "Ravi")
    MemberProfile.objects.filter(pk=ravi.pk).update(phone="+919876500001", district="Nadia")
    asks, _ = volunteer(event, "Sita")
    assert give(boss[0], games["one"], ravi).status_code == 200
    url = f"{BASE}{games['two'].pk}/ask/"
    assert asks.post(url, {"wants": True}, format="json").status_code == 200

    res = boss[0].get(f"{BASE}open/")
    assert res.status_code == 200 and "no-store" in res["Cache-Control"]
    rows = {i["id"]: i for i in res.json()["items"]}
    one, two = rows[str(games["one"].pk)], rows[str(games["two"].pk)]
    assert (one["scorer"]["name"], one["asked"]) == ("Ravi", 0)
    assert set(one["scorer"]) == {"id", "name", "name_hi"}
    assert (two["scorer"], two["asked"]) == (None, 1)
    assert "98765" not in res.content.decode() and "Nadia" not in res.content.decode()

    for client in (phone, asks, APIClient()):
        assert client.get(f"{BASE}open/").status_code in (401, 403)
    # The public pages name nobody who scores or asks.
    for page in ("offline-bundle", "schedule"):
        text = APIClient().get(f"/api/v1/festivals/fair/{page}/").content.decode()
        assert "Ravi" not in text and "Sita" not in text


def test_admins_answer_on_the_schedule(event) -> None:  # noqa: ANN001, F811
    assert scoring_jobs.admin_page(event) == "/events/fair/schedule?scorer=asked"
    event.is_practice = True  # It has no public pages.
    assert scoring_jobs.admin_page(event) == "/work/events/fair/control#matches/asked"


def test_the_wide_role_goes_and_the_people_stay(event) -> None:  # noqa: ANN001, F811
    _, everywhere = _person("wide@example.test", "Wide")
    _, here = _person("here@example.test", "Here")
    RoleAssignment.objects.create(member=everywhere, role="SCORER")
    RoleAssignment.objects.create(member=here, role="SCORER", scope_festival_id=event.pk)
    kept = RoleAssignment.objects.create(member=here, role=Role.ADMIN)
    people = MemberProfile.objects.count()

    importlib.import_module("accounts.migrations.0017_no_wide_scorer").remove(apps, None)

    assert list(RoleAssignment.everything.all()) == [kept]
    assert MemberProfile.objects.count() == people
    rows = HistoryEntry.objects.filter(action="role.remove").order_by("target_label")
    assert [(r.target_label, r.changes) for r in rows] == [
        ("Here", {"role": "SCORER", "event": str(event.pk)}),
        ("Wide", {"role": "SCORER", "event": ""}),
    ]


def test_nobody_gives_the_wide_role_any_more() -> None:
    boss, _ = _person("site@example.test", "Site", Role.ADMIN)  # noqa: F811
    _, ravi = _person("ravi@example.test", "Ravi")
    body = {"member_id": str(ravi.pk), "role": "SCORER"}
    assert boss.post("/api/v1/admin/roles/", body, format="json").status_code == 400


@pytest.mark.parametrize("address", ["matches", "casual/matches"])
def test_the_old_address_to_change_a_match_is_gone(games: Any, boss: Any, address: str) -> None:  # noqa: F811
    """It knew nothing of the lock and of what somebody else changed meanwhile."""
    match = games["one"]
    res = boss[0].patch(f"/api/v1/{address}/{match.pk}/", {"status": "COMPLETED"}, format="json")
    assert res.status_code == 405
    match.refresh_from_db()
    assert match.status == "SCHEDULED"
