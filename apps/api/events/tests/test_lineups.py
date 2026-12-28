"""Spec 017 Part C: the playing XI, picked offline and synced (T013)."""

from __future__ import annotations

import uuid
from datetime import timedelta

import pytest
from django.utils import timezone
from rest_framework.test import APIClient

from accounts.models import RoleAssignment
from accounts.tests.test_member_register import _person
from events.models import Match, MatchLineup
from events.services.team_entries import enter_team
from events.tests.test_team_entries import _event, _team


def _push(
    client: APIClient,
    payload: dict,
    entity_id: str | None = None,
    base: int = 0,
    hours_ago: int = 0,
):  # noqa: ANN202
    made = (timezone.now() - timedelta(hours=hours_ago)).isoformat()
    mutation = {
        "mutation_id": str(uuid.uuid4()),
        "entity_type": "MatchLineup",
        "entity_id": entity_id or str(uuid.uuid4()),
        "operation": "UPSERT",
        "base_version": base,
        "payload": payload,
        "field_timestamps": dict.fromkeys(payload, made),
    }
    res = client.post("/api/v1/sync/push/", {"mutations": [mutation]}, format="json")
    assert res.status_code == 200
    return res.json()["results"][0]


def _setup():  # noqa: ANN202
    ravi, ravi_p = _person("ravi@samaj.test", "Ravi")
    sita, sita_p = _person("sita@samaj.test", "Sita")
    fest, _, group = _event()
    group.module.live_status = "LIVE"
    group.module.save(update_fields=["live_status"])
    home = _team(ravi_p, "Bhatt XI", 14)
    away = _team(sita_p, "Joshi XI", 12, start=20)
    reg_a = enter_team(ravi_p, group, home)
    reg_b = enter_team(sita_p, group, away)
    match = Match.objects.create(
        category=group, side_a_registration=reg_a, side_b_registration=reg_b, round_label="Final"
    )
    ids_a = [str(m.member_id) for m in reg_a.team.members.order_by("member__full_name")]
    ids_b = [str(m.member_id) for m in reg_b.team.members.order_by("member__full_name")]
    return fest, match, (ravi, ravi_p), (sita, sita_p), ids_a, ids_b


@pytest.mark.django_db
def test_manager_picks_eleven_of_fourteen_and_a_twelfth_is_refused():
    """US3 independent test."""
    _, match, (ravi, _), _, ids_a, _ = _setup()
    eleven = ids_a[:11]
    res = _push(
        ravi,
        {
            "match_id": str(match.id),
            "side": "A",
            "players": eleven,
            "captain": eleven[0],
            "keeper": eleven[4],
        },
    )
    assert res["status"] == "APPLIED", res
    lineup = MatchLineup.objects.get(match=match, side="A")
    assert [str(p) for p in lineup.players] == eleven and str(lineup.keeper) == eleven[4]

    res = _push(ravi, {"players": ids_a[:12]}, entity_id=str(lineup.id), base=lineup.version)
    assert res["status"] == "REJECTED_INVALID" and "11" in res["detail"]
    res = _push(ravi, {"captain": ids_a[13]}, entity_id=str(lineup.id), base=lineup.version)
    assert res["status"] == "REJECTED_INVALID"


@pytest.mark.django_db
def test_rights_only_own_side_and_scorers():
    fest, match, (ravi, _), (sita, _), ids_a, ids_b = _setup()
    # Ravi manages side A only.
    res = _push(ravi, {"match_id": str(match.id), "side": "B", "players": ids_b[:11]})
    assert res["status"] == "REJECTED_FORBIDDEN"
    # Players must come from that side's squad.
    res = _push(sita, {"match_id": str(match.id), "side": "B", "players": ids_a[:2]})
    assert res["status"] == "REJECTED_INVALID"
    scorer, scorer_p = _person("scorer@samaj.test", "Scorer")
    RoleAssignment.objects.create(member=scorer_p, role="ADMIN")
    res = _push(scorer, {"match_id": str(match.id), "side": "B", "players": ids_b[:11]})
    assert res["status"] == "APPLIED"
    # Once the match is over the manager can't change it; the Scorer still can.
    match.status = Match.Status.COMPLETED
    match.save()
    lineup = MatchLineup.objects.get(match=match, side="B")
    res = _push(sita, {"players": ids_b[1:12]}, entity_id=str(lineup.id), base=lineup.version)
    assert res["status"] == "REJECTED_FORBIDDEN"


@pytest.mark.django_db
def test_offline_edits_from_two_phones_land_on_one_row_exactly():
    """SC-003: an XI picked offline syncs exactly; two phones that both started it share one row."""
    fest, match, (ravi, _), _, ids_a, _ = _setup()
    scorer, scorer_p = _person("scorer@samaj.test", "Scorer")
    RoleAssignment.objects.create(member=scorer_p, role="ADMIN")
    order = list(reversed(ids_a[:11]))
    first = _push(
        ravi,
        {"match_id": str(match.id), "side": "A", "players": order, "captain": order[2]},
        hours_ago=1,
    )
    assert first["status"] == "APPLIED"
    # The scorer's phone made its own row id offline, with an older edit of the captain only.
    second = _push(
        scorer,
        {"match_id": str(match.id), "side": "A", "captain": order[5]},
        base=0,
        hours_ago=2,
    )
    assert second["status"] in ("APPLIED", "MERGED_WITH_CONFLICT")
    assert MatchLineup.objects.filter(match=match).count() == 1
    lineup = MatchLineup.objects.get(match=match, side="A")
    assert [str(p) for p in lineup.players] == order  # batting order kept exactly
    assert str(lineup.captain) == order[2]  # the newer edit wins

    # Visible to everyone once the match starts, to the side's manager before.
    other, _ = _person("viewer@samaj.test", "Viewer")
    assert other.get("/api/v1/sync/pull/").json()["lineups"] == []
    assert len(ravi.get("/api/v1/sync/pull/").json()["lineups"]) == 1
    match.status = Match.Status.IN_PROGRESS
    match.save()
    rows = other.get("/api/v1/sync/pull/").json()["lineups"]
    assert rows[0]["players"] == order and rows[0]["side"] == "A"


@pytest.mark.django_db
def test_registration_carries_roles_and_lineup_size_for_offline_use():
    _, match, (ravi, _), _, _, _ = _setup()
    regs = ravi.get("/api/v1/sync/pull/").json()["registrations"]
    reg = next(r for r in regs if r["id"] == str(match.side_a_registration_id))
    assert reg["lineup_size"] == 11
    assert [r["code"] for r in reg["team_roles"]] == ["captain", "vice_captain", "keeper"]
    assert any(m["roles"] == ["captain"] for m in reg["team_members"])
