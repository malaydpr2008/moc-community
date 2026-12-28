"""Spec 081: games that nobody counts end with a first, second and third place."""

from __future__ import annotations

import json
from datetime import timedelta
from typing import Any

import pytest
from django.core.cache import cache
from django.db import connection
from django.test.utils import CaptureQueriesContext
from rest_framework.test import APIClient

from accounts.models import MemberProfile, RoleAssignment, VolunteerWork
from accounts.tests.test_member_register import _person
from events import models as m
from events.tests.control_client import (
    act,
    code_of,
    make_admin,
    make_entries,
    make_event,
    make_game,
    make_knockout,
    undo,
)
from events.tests.test_scoring_jobs import give, volunteer

pytestmark = pytest.mark.django_db
Role = RoleAssignment.Role
FAIR = "/api/v1/festivals/fair/"


@pytest.fixture(autouse=True)
def _clean_cache():  # noqa: ANN202
    cache.clear()
    yield
    cache.clear()


@pytest.fixture
def event() -> m.Festival:
    return make_event(0)


@pytest.fixture
def boss(event: m.Festival) -> Any:
    return make_admin(event)


def make_race(event: m.Festival, name: str = "Run", count: int = 5, game: Any = None) -> Any:
    game = game or make_game(event, name, template_type="PARTICIPATION", kind="FUN")
    group = m.EventCategory.objects.create(module=game, name=name, format="DIRECT_PODIUM")
    return group, make_entries(group, count)


def make_songs(event: m.Festival, count: int = 3) -> Any:
    game = make_game(event, "Songs", template_type="JUDGE_RUBRIC", kind="CULTURAL")
    group = m.EventCategory.objects.create(module=game, name="Solo", format="MANUAL")
    return group, make_entries(group, count)


def rows(*ranked: tuple[int, Any]) -> list[dict[str, Any]]:
    return [{"rank": rank, "registration_id": str(entry.pk)} for rank, entry in ranked]


def save(client: Any, group: m.EventCategory, places: list[Any], **more: Any) -> Any:
    body = {"places": places, "publish": True, **more}
    return client.put(f"/api/v1/categories/{group.pk}/podium/", body, format="json")


def clear(client: Any, group: m.EventCategory) -> Any:
    return client.delete(f"/api/v1/categories/{group.pk}/podium/")


def state(group: m.EventCategory) -> str:
    return m.ActivityModule.objects.get(pk=group.module_id).live_status


def shown_to_all(group: m.EventCategory) -> list[tuple[int, str]]:
    cache.clear()
    found = APIClient().get(f"{FAIR}winners/").json()
    places = next((w["places"] for w in found if w["category_id"] == str(group.pk)), [])
    return [(p["rank"], p["registration_id"]) for p in places]


def test_three_taps_and_the_game_is_over(event, boss) -> None:  # noqa: ANN001
    group, (asha, bela, chand, dev, _) = make_race(event)
    phone, ravi = volunteer(event, "Ravi")
    assert save(phone, group, rows((1, asha))).status_code == 403
    give(boss[0], group, ravi)
    # Nobody pressed Start before, and nobody is asked about it.
    res = save(phone, group, rows((1, chand), (2, asha), (3, bela), (3, dev)))
    assert res.status_code == 200, res.content
    assert res.json()["winners_published"] is True
    assert state(group) == "COMPLETED"
    third = sorted([(3, str(bela.pk)), (3, str(dev.pk))])
    found = shown_to_all(group)
    assert found[:2] == [(1, str(chand.pk)), (2, str(asha.pk))] and sorted(found[2:]) == third
    work = VolunteerWork.objects.get(member=ravi, undone=False)
    assert (work.work, work.key) == ("RESULT", f"race:{group.pk}")


def test_a_first_place_alone_is_enough(event, boss) -> None:  # noqa: ANN001
    group, (asha, bela, *_) = make_race(event)
    assert save(boss[0], group, rows((1, asha))).status_code == 200
    assert shown_to_all(group) == [(1, str(asha.pk))]
    # A second without a first is refused, and what was there stays.
    assert save(boss[0], group, rows((2, bela))).json()["code"] == "podium_no_first"
    assert save(boss[0], group, rows((1, bela), (2, bela))).status_code == 400
    assert shown_to_all(group) == [(1, str(asha.pk))]


def test_a_game_with_two_groups_goes_on_until_both_have_winners(event, boss) -> None:  # noqa: ANN001
    client = boss[0]
    men, (one, *_) = make_race(event, "Men")
    women, (two, *_) = make_race(event, "Women", game=men.module)
    make_race(event, "Nobody came", count=0, game=men.module)  # Holds nothing up.
    save(client, men, rows((1, one)))
    assert state(men) == "LIVE"
    save(client, women, rows((1, two)))
    assert state(men) == "COMPLETED"
    # The wrong names are taken away again.
    assert clear(client, women).status_code == 204
    assert state(men) == "LIVE" and shown_to_all(women) == []
    assert clear(client, men).status_code == 204
    assert state(men) == "UPCOMING"
    assert not VolunteerWork.objects.filter(work="RESULT", undone=False).exists()


def test_a_stage_programme_may_have_places_too(event, boss) -> None:  # noqa: ANN001
    group, (asha, bela, chand) = make_songs(event)
    client = boss[0]
    tap = {"action": "LIVE", "entry_id": str(asha.pk)}
    assert client.post(f"{FAIR}stage/{group.pk}/", tap, format="json").status_code == 200
    assert state(group) == "LIVE"
    assert save(client, group, rows((1, bela), (2, chand))).status_code == 200
    group.refresh_from_db()
    assert group.stage_over_at is not None and state(group) == "COMPLETED"
    assert shown_to_all(group) == [(1, str(bela.pk)), (2, str(chand.pk))]
    assert m.PerformanceEntry.objects.get(registration=asha).status == "COMPLETED"
    # Without the places it is still over: it is opened again on its own page.
    assert clear(client, group).status_code == 204
    assert state(group) == "COMPLETED" and shown_to_all(group) == []


def test_its_scorer_only_marks_who_is_on_stage(event, boss) -> None:  # noqa: ANN001
    group, (asha, *_) = make_songs(event)
    phone, ravi = volunteer(event, "Ravi")
    give(boss[0], group, ravi)
    assert save(phone, group, rows((1, asha))).status_code == 403
    assert clear(phone, group).status_code == 403
    assert shown_to_all(group) == []


def test_two_people_enter_the_same_race(event, boss) -> None:  # noqa: ANN001
    group, (asha, bela, chand, *_) = make_race(event)
    other = make_admin(event, "Om")[0]
    first = rows((1, asha), (2, bela))
    assert save(boss[0], group, first, shown=[]).status_code == 200
    # Om began when there was nothing, and must not write over it.
    late = save(other, group, rows((1, chand)), shown=[])
    assert (late.status_code, late.json()["code"]) == (409, "changed_meanwhile")
    assert shown_to_all(group) == [(1, str(asha.pk)), (2, str(bela.pk))]
    # The same names again are no clash: the answer got lost on the way.
    assert save(boss[0], group, first, shown=[]).status_code == 200
    # Whoever has seen them may change them. The order of the list says nothing.
    seen = list(reversed(first))
    assert save(other, group, rows((1, chand)), shown=seen).status_code == 200
    assert shown_to_all(group) == [(1, str(chand.pk))]


def test_not_before_the_day_and_not_after_it(event, boss) -> None:  # noqa: ANN001
    group, (asha, *_) = make_race(event)
    phone, ravi = volunteer(event, "Ravi")
    owner, _ = _person("owner@example.test", "Owner", Role.ADMIN)
    give(boss[0], group, ravi)
    for days, code in ((3, "not_yet"), (-9, "event_over")):
        event.start_date += timedelta(days=days)
        event.end_date += timedelta(days=days)
        event.save()
        for res in (save(phone, group, rows((1, asha))), clear(phone, group)):
            assert (res.status_code, res.json()["code"]) == (403, code)
        assert shown_to_all(group) == []
    assert save(owner, group, rows((1, asha))).status_code == 200


def test_strangers_and_helpers_enter_nothing(event, boss) -> None:  # noqa: ANN001
    group, (asha, *_) = make_race(event)
    helper, _ = volunteer(event, "Meera")
    writer, person = _person("w@example.test", "Writer")
    RoleAssignment.objects.create(member=person, role=Role.JOURNALIST, scope_festival_id=event.pk)
    for client in (helper, writer, APIClient()):
        assert save(client, group, rows((1, asha))).status_code in (401, 403)
        assert clear(client, group).status_code in (401, 403)
    assert shown_to_all(group) == [] and state(group) == "UPCOMING"


def test_undo_in_control_opens_the_game_again(event, boss) -> None:  # noqa: ANN001
    group, (asha, bela, *_) = make_race(event)
    done = act(boss[0], "PODIUM", group, places=rows((1, asha), (2, bela)))
    assert code_of(done) == "APPLIED"
    assert state(group) == "COMPLETED"
    assert undo(boss[0], done)["status"] == "APPLIED"
    assert state(group) != "COMPLETED" and shown_to_all(group) == []


def test_a_group_with_matches_keeps_its_own_way(event, boss) -> None:  # noqa: ANN001
    games = make_knockout(make_game(event))
    group = games["one"].category
    entry = games["one"].side_a_registration
    refused = save(boss[0], group, rows((1, entry)))
    assert (refused.status_code, refused.json()["code"][:17]) == (409, "activity_not_live")
    assert save(boss[0], group, rows((1, entry)), override_not_live=True).status_code == 200
    # Its matches still say how far the game has got.
    assert state(group) != "COMPLETED"


def test_the_list_of_groups_never_waits_for_a_draw_of_a_race(event) -> None:  # noqa: ANN001
    owner, _ = _person("owner@example.test", "Owner", Role.ADMIN)
    race, _ = make_race(event)
    songs, _ = make_songs(event)
    game = make_knockout(make_game(event))["one"].category
    groups = {g["id"]: g for g in owner.get(f"{FAIR}dashboard/").json()["groups"]}
    found = {k: (g["stage"], g["needs_draw"], g["drawn"]) for k, g in groups.items()}
    assert found[str(race.pk)] == (False, False, False)
    assert found[str(songs.pk)] == (True, False, False)
    assert found[str(game.pk)] == (False, True, True)


def test_a_crowd_asks_for_the_winners(event, boss) -> None:  # noqa: ANN001
    group, (asha, biju, *_) = make_race(event)
    save(boss[0], group, rows((1, asha)))
    names = lambda: [  # noqa: E731
        place["name"]
        for row in APIClient().get(f"{FAIR}winners/").json()
        for place in row["places"]
    ]
    assert names() == [asha.display_name]
    with CaptureQueriesContext(connection) as asked:
        assert names() == [asha.display_name]
    assert not [q for q in asked.captured_queries if "eventcategory" in q["sql"]]
    # Whoever saves sees the new names at once, and so does everybody else.
    save(boss[0], group, rows((1, biju)))
    assert names() == [biju.display_name]
    clear(boss[0], group)
    assert names() == []


def test_nothing_private_is_in_the_answer(event, boss) -> None:  # noqa: ANN001
    group, (asha, *_) = make_race(event)
    secrets = {
        "phone": "+919811122233",
        "address": "Hidden lane 7",
        "email": "hidden@example.test",
        "father_or_spouse_name": "Hidden Father",
        "district": "Hidden District",
        "date_of_birth": "1987-06-05",
    }
    MemberProfile.objects.filter(pk=asha.member_id).update(**secrets, village_unit="Rampur")
    kept = json.dumps(save(boss[0], group, rows((1, asha))).json())
    winners = APIClient().get(f"{FAIR}winners/").content.decode()
    page = APIClient().get(f"/api/v1/categories/{group.pk}/").content.decode()
    for text in (kept, winners, page):
        assert asha.display_name in text
        assert not [value for value in secrets.values() if value in text]
    assert "Rampur" in page
