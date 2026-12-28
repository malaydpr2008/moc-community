"""Spec 028 (T061/T062): pairing two players loses no answer or rules acceptance."""

from __future__ import annotations

from datetime import timedelta
from typing import Any

import pytest
from django.utils import timezone
from rest_framework.test import APIClient

from accounts.models import MemberProfile, RoleAssignment
from accounts.services.guests import create_guest_profile, merge_guest_into_profile
from events.models import (
    EventRegistration,
    Team,
    TeamMember,
)
from events.tests.test_registration_excel import (
    _setup_excel_festival,
    _upload,
    _user_client,
    _xlsx_bytes,
)

ROUTES = ["combine", "sheet", "excel", "excel_reactivate"]
PROMPTS = [
    {
        "key": "size",
        "label": "Kit size",
        "label_hi": "किट का नाप",
        "kind": "choice",
        "choices": [
            {"value": "s", "label": "Small", "label_hi": "छोटा"},
            {"value": "l", "label": "Large", "label_hi": "बड़ा"},
        ],
        "required": True,
        "is_public": False,
    }
]


def _env() -> dict[str, Any]:
    env = _setup_excel_festival(slug="pair-carry")
    fest, cat = env["festival"], env["cats"]["b_men_open_d"]
    fest.is_published = True
    fest.save()
    module = cat.module
    module.intake_prompts = PROMPTS
    module.rules_declaration_required = True
    module.save()
    client, admin = _user_client("pair@samaj.test", "Pair Admin", RoleAssignment.Role.ADMIN)
    env.update(cat=cat, module=module, client=client, admin=admin)
    return env


def _single(
    env: dict[str, Any], name: str, phone: str, *, size: str, accepted: bool = True
) -> EventRegistration:
    member = create_guest_profile(full_name=name, phone=f"+91{phone}", gender="MALE")
    return EventRegistration.objects.create(
        category=env["cat"],
        member=member,
        needs_partner=True,
        custom_intake_responses={"size": size},
        rules_declaration_accepted_at=timezone.now() if accepted else None,
    )


def _pair(env: dict[str, Any], route: str, a: EventRegistration, b: EventRegistration):  # noqa: ANN202
    slug, cat, client = env["festival"].slug, env["cat"], env["client"]
    if route == "combine":
        res = client.post(
            f"/api/v1/categories/{cat.id}/pairs/combine/",
            {"registration_a_id": str(a.id), "registration_b_id": str(b.id)},
            format="json",
        )
    elif route == "sheet":
        res = client.patch(
            f"/api/v1/festivals/{slug}/participant-sheet/{a.id}/direct-edit/",
            {"partner_registration_id": str(b.id)},
            format="json",
        )
    else:
        if route == "excel_reactivate":
            team = Team.objects.create(category=cat, name="Old pair")
            for reg in (a, b):
                TeamMember.objects.create(team=team, member=reg.member)
            EventRegistration.objects.create(
                category=cat, team=team, status=EventRegistration.Status.WITHDRAWN
            )
        head = "Game / Activity|Play Format|Group|Age Tier|Player Name|Partner / Team|Status"
        names = [(a.member, b.member), (b.member, a.member)]
        rows = [
            ["Badminton", "Doubles", "Men", "Open", p.full_name, q.full_name, "Registered"]
            + [p.phone[-10:]]
            for p, q in names
        ]
        sheet = _xlsx_bytes([[*head.split("|"), "Mobile No."], *rows])
        res = client.post(
            f"/api/v1/festivals/{slug}/registrations/import/commit/",
            {"file": _upload(sheet)},
            format="multipart",
        )
    assert res.status_code in (200, 201), res.content
    pair = EventRegistration.objects.get(category=cat, status="REGISTERED")
    assert pair.team is not None
    assert set(pair.team.members.values_list("member_id", flat=True)) == {a.member_id, b.member_id}
    return pair


def _sheet_entry(env: dict[str, Any], client: Any, pair: EventRegistration) -> dict[str, Any]:
    res = client.get(f"/api/v1/festivals/{env['festival'].slug}/participant-sheet/")
    assert res.status_code == 200, res.content
    return next(r for r in res.json()["rows"] if r["registration_id"] == str(pair.id))


@pytest.mark.django_db
@pytest.mark.parametrize("route", ROUTES)
def test_answers_and_rules_are_kept_and_stay_private(route: str) -> None:
    env = _env()
    a = _single(env, "Pair One", "9876811001", size="s")
    b = _single(env, "Pair Two", "9876811002", size="l")

    pair = _pair(env, route, a, b)

    assert pair.custom_intake_responses == {"size": "s"}
    assert pair.rules_declaration_accepted_at is not None
    assert "Pair Two – Kit size: Large" in pair.notes
    staff_row = _sheet_entry(env, env["client"], pair)
    assert "Kit size" in str(staff_row)
    public = APIClient().get(f"/api/v1/festivals/{env['festival'].slug}/participant-sheet/")
    assert str(pair.id) in public.content.decode()
    for private in ("Kit size", "Large", "किट का नाप", "rules_declaration_accepted_at"):
        assert private not in public.content.decode()


@pytest.mark.django_db
@pytest.mark.parametrize("route", ROUTES)
def test_the_pair_accepted_the_rules_only_when_both_players_did(route: str) -> None:
    env = _env()
    a = _single(env, "Pair One", "9876811001", size="s")
    b = _single(env, "Pair Two", "9876811002", size="s", accepted=False)
    pair = _pair(env, route, a, b)
    assert pair.rules_declaration_accepted_at is None
    assert "Rules accepted only by Pair One" in pair.notes
    assert "Kit size" not in pair.notes  # The same answer is not repeated.


@pytest.mark.django_db
def test_merging_a_guest_fills_the_kept_entrys_empty_answers() -> None:
    env = _env()
    guest_entry = _single(env, "Ravi Guest", "9876811003", size="l")
    _, member = _user_client("ravi@samaj.test", "Ravi Member", gender="MALE")
    kept = EventRegistration.objects.create(
        category=env["cat"], member=member, needs_partner=True, custom_intake_responses={"size": ""}
    )
    merge_guest_into_profile(guest_entry.member, member)
    kept.refresh_from_db()
    assert kept.custom_intake_responses == {"size": "l"}
    assert kept.rules_declaration_accepted_at == guest_entry.rules_declaration_accepted_at


@pytest.mark.django_db
def test_merging_a_guest_never_replaces_the_kept_entrys_own_answers() -> None:
    env = _env()
    guest_entry = _single(env, "Ravi Guest", "9876811003", size="l")
    _, member = _user_client("ravi@samaj.test", "Ravi Member", gender="MALE")
    earlier = timezone.now() - timedelta(days=2)
    kept = EventRegistration.objects.create(
        category=env["cat"],
        member=member,
        needs_partner=True,
        custom_intake_responses={"size": "s"},
        rules_declaration_accepted_at=earlier,
    )
    merge_guest_into_profile(guest_entry.member, member)
    kept.refresh_from_db()
    assert kept.custom_intake_responses == {"size": "s"}
    assert kept.rules_declaration_accepted_at == earlier


def _give(env: dict[str, Any], a: EventRegistration, **partner: Any):  # noqa: ANN202
    url = f"/api/v1/categories/{env['cat'].id}/pairs/combine/"
    return env["client"].post(url, {"registration_a_id": str(a.id), **partner}, format="json")


@pytest.mark.django_db
def test_a_partner_who_is_not_in_the_group_yet():
    env = _env()
    one = _single(env, "Asha One", "9000000001", size="s")
    two = _single(env, "Bela Two", "9000000002", size="l")
    three = _single(env, "Chetan Three", "9000000003", size="l")
    known = create_guest_profile(full_name="Dev Known", phone="+919000000004")

    made = _give(env, one, guest_b_name="  Esha   New ")
    assert made.status_code == 201, made.content
    assert made.json()["display_name"] == "Asha One & Esha New"
    # The same request again makes nobody twice.
    assert _give(env, one, guest_b_name="Esha New").status_code == 409
    assert MemberProfile.objects.filter(full_name="Esha New").count() == 1

    made = _give(env, two, member_b_id=str(known.pk))
    assert made.status_code == 201, made.content
    assert "9000000004" not in made.content.decode()
    pair = EventRegistration.objects.get(pk=made.json()["id"])
    assert {m.member_id for m in pair.team.members.all()} == {two.member_id, known.pk}
    # The answers of the one who looked go into the pair.
    assert pair.custom_intake_responses["size"]

    # Somebody who is in a pair here is not taken twice, and nobody pairs with themselves.
    taken = _give(env, three, member_b_id=str(known.pk))
    assert (taken.status_code, taken.json()["code"]) == (409, "already_entered")
    assert _give(env, three, member_b_id=str(three.member_id)).status_code == 400
    assert _give(env, three).status_code == 400
    assert _give(env, three, guest_b_name="X Y", member_b_id=str(known.pk)).status_code == 400
    three.refresh_from_db()
    assert three.needs_partner is True


@pytest.mark.django_db
def test_a_partner_who_looks_here_too_keeps_one_entry():
    env = _env()
    one = _single(env, "Asha One", "9000000001", size="s")
    two = _single(env, "Bela Two", "9000000002", size="s")
    assert _give(env, one, member_b_id=str(two.member_id)).status_code == 201
    assert EventRegistration.objects.filter(category=env["cat"]).count() == 1


@pytest.mark.django_db
def test_the_limit_is_asked_about_and_strangers_are_refused():
    env = _env()
    env["festival"].max_sports_per_person = 0
    env["festival"].save()
    one = _single(env, "Asha One", "9000000001", size="s")
    known = create_guest_profile(full_name="Dev Known")
    over = _give(env, one, member_b_id=str(known.pk))
    assert (over.status_code, over.json()["code"]) == (409, "entry_limit_exceeded")
    assert not EventRegistration.objects.filter(member=known).exists()

    anyway = {"member_b_id": str(known.pk), "override_cap": True}
    plain, _ = _user_client("plain@samaj.test", "Plain Member", None)
    for client in (plain, APIClient()):
        assert _give({**env, "client": client}, one, **anyway).status_code in (401, 403)
    assert _give(env, one, **anyway).status_code == 201


@pytest.mark.django_db
def test_the_people_list_says_who_looks_for_a_partner():
    env = _env()
    one = _single(env, "Asha One", "9000000001", size="s")
    url = f"/api/v1/festivals/{env['festival'].slug}/people/"

    def look() -> dict[str, Any]:
        people = env["client"].get(url).json()["people"]
        return {p["name"]: p["games"][0]["looking_entry"] for p in people if p["games"]}

    assert look()["Asha One"] == str(one.pk)
    assert _give(env, one, guest_b_name="Esha New").status_code == 201
    assert look() == {**look(), "Asha One": None, "Esha New": None}
