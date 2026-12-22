"""Spec 031 FR-005 (T003): a player added by name on a phone with no internet. The phone gives
the card its id, so the XI saved after it already holds the new player. Made-up people only."""

from __future__ import annotations

import uuid
from typing import Any

import pytest
from django.db import IntegrityError

from accounts.models import MemberProfile, RoleAssignment
from accounts.tests.test_member_register import _person
from events.models import EventCategory, Match, MatchLineup, TeamMember
from events.tests.test_lineups import _setup
from sync_engine import services as sync

NAME = "Kiran Test"


def _mutation(entity: str, entity_id: str, payload: dict, base: int = 0) -> dict[str, Any]:
    return {
        "mutation_id": str(uuid.uuid4()),
        "entity_type": entity,
        "entity_id": entity_id,
        "operation": "UPSERT",
        "base_version": base,
        "payload": payload,
        "field_timestamps": dict.fromkeys(payload, "2027-01-02T10:00:00Z"),
    }


def _add(match: Match, card: str, name: str = NAME) -> dict[str, Any]:
    payload = {"registration_id": str(match.side_a_registration_id), "name": name}
    return _mutation("TeamEntryPlayer", card, payload)


def _push(client: Any, *mutations: dict) -> list[dict]:
    res = client.post("/api/v1/sync/push/", {"mutations": list(mutations)}, format="json")
    assert res.status_code == 200, res.content
    return res.json()["results"]


def _organizer(fest: Any) -> Any:
    client, profile = _person("org-ground@samaj.test", "Org")
    RoleAssignment.objects.create(member=profile, role="ORGANIZER", scope_festival_id=fest.id)
    return client


def _squad_size(match: Match) -> int:
    return TeamMember.objects.filter(team=match.side_a_registration.team).count()


@pytest.mark.django_db
def test_a_player_added_offline_gets_a_card_and_is_in_the_xi_sent_with_it():
    fest, match, _, _, ids_a, _ = _setup()
    org = _organizer(fest)
    card = str(uuid.uuid4())
    add = _add(match, card)
    xi = _mutation(
        "MatchLineup",
        str(uuid.uuid4()),
        {"match_id": str(match.id), "side": "A", "players": [*ids_a[:6], card]},
    )
    results = _push(org, add, xi)
    assert [r["status"] for r in results] == ["APPLIED", "APPLIED"], results
    guest = MemberProfile.objects.get(pk=card)
    assert guest.is_guest_profile and guest.claim_code and guest.full_name == NAME
    assert card in [str(p) for p in MatchLineup.objects.get(match=match, side="A").players]
    assert match.side_a_registration.team.lasting_team.players.filter(member=guest).exists()

    # A repeat, with the same or a new mutation id, changes nothing.
    size = _squad_size(match)
    assert _push(org, add)[0]["status"] == "ALREADY_APPLIED"
    assert _push(org, _add(match, card))[0]["status"] == "APPLIED"
    assert _squad_size(match) == size
    assert MemberProfile.objects.filter(full_name=NAME).count() == 1


@pytest.mark.django_db
def test_only_organizers_and_the_teams_manager_can_add_offline():
    fest, match, (ravi, _), (sita, _), _, _ = _setup()
    scorer, profile = _person("scorer-ground@samaj.test", "Scorer")
    RoleAssignment.objects.create(member=profile, role="SCORER", scope_festival_id=fest.id)
    for client in (scorer, sita):  # A Scorer, and the other team's manager.
        res = _push(client, _add(match, str(uuid.uuid4())))[0]
        assert (res["status"], res["detail"]) == ("REJECTED_FORBIDDEN", "forbidden")
    assert not MemberProfile.objects.filter(full_name=NAME).exists()
    assert _push(ravi, _add(match, str(uuid.uuid4())))[0]["status"] == "APPLIED"

    # A manager can't once entries are closed; an Organizer still can.
    EventCategory.objects.filter(pk=match.category_id).update(registration_open=False, squad_max=20)
    late = _push(ravi, _add(match, str(uuid.uuid4()), "Late Test"))[0]
    assert late["detail"] == "entries_closed"
    ok = _push(_organizer(fest), _add(match, str(uuid.uuid4()), "Late Test"))[0]
    assert ok["status"] == "APPLIED"


@pytest.mark.django_db
def test_a_refused_add_leaves_no_card_behind():
    fest, match, _, (_, sita_p), _, ids_b = _setup()
    org = _organizer(fest)
    size = _squad_size(match)
    EventCategory.objects.filter(pk=match.category_id).update(squad_max=size)
    full = _push(org, _add(match, str(uuid.uuid4())))[0]
    assert (full["status"], full["detail"]) == ("REJECTED_INVALID", "squad_too_big")
    EventCategory.objects.filter(pk=match.category_id).update(squad_max=size + 5)
    assert _push(org, _add(match, str(uuid.uuid4()), "  "))[0]["detail"] == "name_needed"
    # The id of a card that exists can't be used to pull that person into the team.
    assert _push(org, _add(match, ids_b[0]))[0]["detail"] == "invalid_payload"
    bad = _mutation("TeamEntryPlayer", str(uuid.uuid4()), {"registration_id": "x", "name": NAME})
    assert _push(org, bad)[0]["detail"] == "not_team_entry"
    assert not MemberProfile.objects.filter(full_name=NAME).exists()
    assert _squad_size(match) == size


@pytest.mark.django_db
def test_the_pull_carries_the_squad_limit_and_no_private_fields_of_the_new_player():
    fest, match, (ravi, _), _, _, _ = _setup()
    EventCategory.objects.filter(pk=match.category_id).update(squad_max=16)
    card = str(uuid.uuid4())
    assert _push(_organizer(fest), _add(match, card))[0]["status"] == "APPLIED"
    MemberProfile.objects.filter(pk=card).update(
        phone="+919800004321", father_or_spouse_name="Hidden Parent", address="Hidden Lane"
    )
    viewer, _ = _person("viewer-ground@samaj.test", "Viewer")
    for client in (ravi, viewer):
        rows = client.get("/api/v1/sync/pull/").json()["registrations"]
        row = next(r for r in rows if r["id"] == str(match.side_a_registration_id))
        assert row["squad_max"] == 16
        assert card in {m["member_id"] for m in row["team_members"]}
        text = str(row)
        assert "9800004321" not in text and "Hidden" not in text
        code = MemberProfile.objects.get(pk=card).claim_code
        assert code not in text


@pytest.mark.django_db
def test_a_push_sent_twice_at_once_answers_already_applied(monkeypatch: pytest.MonkeyPatch):
    """The second copy passed the "seen before?" check while the first was still saving."""
    fest, match, _, _, _, _ = _setup()
    org = _organizer(fest)
    add = _add(match, str(uuid.uuid4()))
    assert _push(org, add)[0]["status"] == "APPLIED"
    size = _squad_size(match)

    def lost_the_race(actor: Any, mut: dict) -> dict:
        raise IntegrityError("duplicate key")

    monkeypatch.setattr(sync, "_apply_single_mutation", lost_the_race)
    assert _push(org, add)[0]["status"] == "ALREADY_APPLIED"
    assert _squad_size(match) == size
    # Any other database refusal is still an error, never a silent "done".
    with pytest.raises(IntegrityError):
        _push(org, _add(match, str(uuid.uuid4())))
