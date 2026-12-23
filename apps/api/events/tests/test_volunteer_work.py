"""Spec 055 story 4: the record of volunteers survives every deletion; only the owner sees it."""

from __future__ import annotations

import json
from io import BytesIO
from typing import Any

import pytest
from openpyxl import load_workbook

from accounts.models import MemberProfile, VolunteerWork
from accounts.services.guests import merge_guest_into_profile
from accounts.services.roles import assign_role
from accounts.tests.test_member_register import _person
from events import models as m
from events.services import clean_up, volunteer_work
from events.tests.control_client import (
    act,
    code_of,
    make_admin,
    make_event,
    make_game,
    make_knockout,
    undo,
)
from events.tests.test_scoring_jobs import WIN, give, volunteer

pytestmark = pytest.mark.django_db
URL = "/api/v1/admin/volunteer-record/"


@pytest.fixture
def owner() -> Any:
    client, person = _person("owner@example.test", "Owner")
    assign_role(person, "ADMIN")
    return client, person


def scored(event: m.Festival) -> tuple[Any, Any, Any, dict]:
    """Ravi started a match and entered its result."""
    games = make_knockout(make_game(event))
    boss = make_admin(event)
    phone, ravi = volunteer(event, "Ravi")
    give(boss[0], games["one"], ravi)
    assert code_of(act(phone, "START", games["one"])) == "APPLIED"
    done = act(phone, "RESULT", games["one"], **WIN)
    assert code_of(done) == "APPLIED"
    return phone, ravi, games, done


def lines(person: MemberProfile) -> dict[str, tuple[int, bool]]:
    return {w.work: (w.points, w.undone) for w in VolunteerWork.objects.filter(member=person)}


def test_work_is_counted_once_and_taken_out_when_undone(owner) -> None:  # noqa: ANN001
    event = make_event(0)
    phone, ravi, games, done = scored(event)
    assert lines(ravi) == {"STARTED": (1, False), "RESULT": (2, False)}
    undo(phone, done)
    assert lines(ravi)["RESULT"] == (2, True)
    act(phone, "RESULT", games["one"], **WIN)
    assert lines(ravi) == {"STARTED": (1, False), "RESULT": (2, False)}
    row = owner[0].get(URL).json()[0]
    assert (row["name"], row["points"], row["scored"], row["started"]) == ("Ravi", 3, 1, 1)


def test_a_match_counted_live_gives_more() -> None:
    event = make_event(0)
    game = make_game(event)
    match = make_knockout(game)["one"]
    _, ravi = volunteer(event, "Ravi")
    match.score_payload = {"rally_setup": {}, "sets": []}
    match.status = "COMPLETED"
    volunteer_work.match_changed(ravi, match, "IN_PROGRESS")
    volunteer_work.match_changed(ravi, match, "COMPLETED")
    assert lines(ravi) == {"LIVE": (5, False)}


def test_a_takeover_is_noted_without_points() -> None:
    event = make_event(0)
    games = make_knockout(make_game(event))
    boss = make_admin(event)
    phone, ravi = volunteer(event, "Ravi")
    give(boss[0], games["one"], ravi)
    give(boss[0], games["one"], instead_of=str(ravi.pk))
    assert lines(ravi) == {"TAKEN_OVER": (0, False)}
    give(boss[0], games["two"], ravi, sure=True)
    phone.post(f"/api/v1/festivals/fair/scoring/{games['two'].pk}/give-up/")
    assert lines(ravi) == {"TAKEN_OVER": (0, False), "GAVE_BACK": (0, False)}
    # Event admins are no volunteers.
    act(boss[0], "RESULT", games["one"], **WIN)
    assert not VolunteerWork.objects.filter(member=boss[1]).exists()


def test_every_deletion_leaves_the_record(owner) -> None:  # noqa: ANN001
    event = make_event(0)
    phone, ravi, games, _ = scored(event)
    before = owner[0].get(URL).json()
    phone.put("/api/v1/festivals/fair/volunteer/", {"tasks": []}, format="json")
    assert owner[0].get(URL).json() == before
    m.Match.objects.filter(pk=games["one"].pk).delete()
    m.ActivityModule.objects.filter(festival=event).delete()
    assert owner[0].get(URL).json() == before
    clean_up.remove_event(event)
    assert not m.Festival.objects.filter(pk=event.pk).exists()
    after = owner[0].get(URL).json()
    assert after == before
    assert after[0]["lines"][0]["event_name"] == "Fair"
    assert after[0]["lines"][0]["game_name"] == "Net game"
    # Round and court, but no names of players (FR-014).
    assert after[0]["lines"][0]["what"] == "Open, Semi-final, Court 1"
    assert "player" not in str(after).lower()


def test_a_card_with_a_record_is_never_deleted_and_never_blocks() -> None:
    kept = MemberProfile.objects.create(full_name="Kept", is_guest_profile=True)
    gone = MemberProfile.objects.create(full_name="Gone", is_guest_profile=True)
    from django.utils import timezone

    VolunteerWork.objects.create(member=kept, work="STARTED", key="match:1", done_at=timezone.now())
    clean_up._delete_people(MemberProfile.objects.filter(pk__in=[kept.pk, gone.pk]))
    assert list(MemberProfile.objects.filter(pk__in=[kept.pk, gone.pk])) == [kept]
    # Joining two cards of one person joins their lines.
    _, target = _person("target@example.test", "Target")
    VolunteerWork.objects.create(
        member=target, work="STARTED", key="match:1", done_at=timezone.now()
    )
    VolunteerWork.objects.create(member=kept, work="NEWS", key="news:1", done_at=timezone.now())
    merge_guest_into_profile(kept, target)
    assert sorted(lines(target)) == ["NEWS", "STARTED"]


def test_only_a_site_admin_sees_it(owner) -> None:  # noqa: ANN001
    event = make_event(0)
    phone, ravi, _, _ = scored(event)
    organizer, person = _person("org@example.test", "Org")
    assign_role(person, "ORGANIZER")
    one_event, limited = _person("one@example.test", "One")
    assign_role(limited, "ORGANIZER", scope_festival_id=event.pk)
    admin = make_admin(event, "Om")[0]
    for client in (phone, organizer, one_event, admin):
        assert client.get(URL).status_code == 403
        assert client.get(f"{URL}sheet/").status_code == 403
    res = owner[0].get(URL)
    assert res["Cache-Control"] == "private, no-store"
    # No other reply says that there is a record, not even to the person or an event admin.
    for client, path in (
        (phone, "/api/v1/auth/session/"),
        (phone, "/api/v1/sync/pull/"),
        (phone, "/api/v1/festivals/fair/volunteer/"),
        (phone, "/api/v1/festivals/fair/scoring/"),
        (phone, "/api/v1/festivals/fair/control/"),
        (admin, "/api/v1/festivals/fair/volunteers/"),
        (admin, "/api/v1/festivals/fair/control/"),
        (organizer, f"/api/v1/admin/members/{ravi.pk}/"),
        (organizer, "/api/v1/admin/history/"),
    ):
        answer = client.get(path).json()
        if path.endswith("/control/"):
            answer.pop("games", None)  # The rules of the games: a set has points of its own.
        text = json.dumps(answer).replace(" ", "").lower()
        assert "volunteer_work" not in text and "volunteer-record" not in text, path
        assert "taken_over" not in text and '"points":' not in text, path


def test_practice_and_site_admins_are_left_out(owner) -> None:  # noqa: ANN001
    event = make_event(0)
    match = make_knockout(make_game(event))["one"]
    _, ravi = volunteer(event, "Ravi")
    match.status = "COMPLETED"
    m.VolunteerRequest.objects.create(
        festival=event,
        member=owner[1],
        tasks=["SCORER"],
        approved_tasks=["SCORER"],
        status="APPROVED",
        asked_at=event.created_at,
    )
    volunteer_work.match_changed(owner[1], match, "SCHEDULED")
    event.is_practice = True
    match.category.module.festival = event
    volunteer_work.match_changed(ravi, match, "SCHEDULED")
    assert not VolunteerWork.objects.exists()


def test_the_sheet_has_every_line_and_no_formula(owner) -> None:  # noqa: ANN001
    event = make_event(0)
    _, ravi, _, _ = scored(event)
    MemberProfile.objects.filter(pk=ravi.pk).update(full_name="=1+1")
    res = owner[0].get(f"{URL}sheet/")
    page = load_workbook(BytesIO(res.content)).active
    assert page.max_row == 3
    assert page["A2"].value == "'=1+1"
