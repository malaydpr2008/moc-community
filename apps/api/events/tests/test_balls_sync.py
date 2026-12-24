"""Spec 031 Part B (SC-003): balls saved on a phone with no signal, sent later through sync.

The phone sends the whole ball list of a match as one outbox item (a later save replaces a
waiting one), so out-of-order balls can't happen; what remains is a repeat push, a stale copy and
a phone whose scorecard another Scorer has taken over. Made-up people only.
"""

from __future__ import annotations

import uuid
from typing import Any

import pytest

from accounts.models import RoleAssignment
from accounts.tests.test_member_register import _person
from events.models import Match
from events.services.innings import take_scoring
from events.tests.test_balls import SCRIPTS, _real_ids
from events.tests.test_scorecards import _with_lineups


def _push(client: Any, match: Match, payload: dict, base: int, mutation_id: str = "") -> dict:
    fields = {"score_payload": payload, "status": "IN_PROGRESS"}
    mutation = {
        "mutation_id": mutation_id or str(uuid.uuid4()),
        "entity_type": "Match",
        "entity_id": str(match.id),
        "operation": "UPSERT",
        "base_version": base,
        "payload": fields,
        "field_timestamps": dict.fromkeys(fields, "2027-01-02T10:00:00Z"),
    }
    res = client.post("/api/v1/sync/push/", {"mutations": [mutation]}, format="json")
    assert res.status_code == 200, res.content
    return res.json()["results"][0]


def _scorer(match: Match, email: str) -> tuple[Any, Any]:
    client, profile = _person(email, email.split("@")[0])
    RoleAssignment.objects.create(
        member=profile,
        role=RoleAssignment.Role.ORGANIZER,
        scope_festival_id=match.category.module.festival_id,
    )
    return client, profile


def _balls(bat: list[str], bowl: list[str], upto: int | None = None) -> dict:
    script = SCRIPTS[0]
    balls = _real_ids(script["balls"], bat, bowl)
    return {
        "balls": balls[:upto] if upto else balls,
        "ball_setup": script["setup"],
        "reduced_overs": script["over_limit"],
    }


@pytest.mark.django_db
def test_an_offline_over_arrives_as_one_save_and_a_repeat_push_changes_nothing() -> None:
    match, bat, bowl = _with_lineups()
    client, profile = _scorer(match, "first-scorer@samaj.test")
    take_scoring(match, profile)
    mid = str(uuid.uuid4())
    res = _push(client, match, _balls(bat, bowl, 6), base=match.version, mutation_id=mid)
    assert res["status"] == "APPLIED", res
    saved = Match.objects.get(pk=match.pk)
    assert len(saved.score_payload["balls"]) == 6
    assert saved.score_payload["mode"] == "FULL" and saved.score_payload["live"]["innings"] == 1

    again = _push(client, match, _balls(bat, bowl, 6), base=match.version, mutation_id=mid)
    assert again["status"] in ("APPLIED", "DUPLICATE", "ALREADY_APPLIED"), again
    assert Match.objects.get(pk=match.pk).version == saved.version


@pytest.mark.django_db
def test_a_phone_whose_scorecard_was_taken_over_cannot_overwrite_the_balls() -> None:
    match, bat, bowl = _with_lineups()
    old_client, old = _scorer(match, "old-scorer@samaj.test")
    new_client, new = _scorer(match, "new-scorer@samaj.test")
    take_scoring(match, old)
    assert _push(old_client, match, _balls(bat, bowl, 4), base=match.version)["status"] == "APPLIED"

    match.refresh_from_db()
    take_scoring(match, new, take_over=True)
    match.refresh_from_db()
    res = _push(new_client, match, _balls(bat, bowl, 8), base=match.version)
    assert res["status"] == "APPLIED", res

    # The old phone comes back online with the balls it saved before it lost the hold.
    late = _push(old_client, match, _balls(bat, bowl, 5), base=2)
    assert late["status"].startswith("REJECTED"), late
    assert "scoring_taken_over" in (late.get("detail") or late.get("code") or str(late))
    assert len(Match.objects.get(pk=match.pk).score_payload["balls"]) == 8


@pytest.mark.django_db
def test_a_short_copy_from_a_list_is_refused_by_sync_too() -> None:
    match, bat, bowl = _with_lineups()
    client, profile = _scorer(match, "list-scorer@samaj.test")
    take_scoring(match, profile)
    assert _push(client, match, _balls(bat, bowl, 6), base=match.version)["status"] == "APPLIED"
    match.refresh_from_db()
    slim = {k: v for k, v in match.score_payload.items() if k != "balls"}
    slim["balls_omitted"] = 6
    res = _push(client, match, slim, base=match.version)
    assert res["status"].startswith("REJECTED"), res
    assert len(Match.objects.get(pk=match.pk).score_payload["balls"]) == 6
