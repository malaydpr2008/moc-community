"""Spec 051, stories 1 and 2: volunteer with one tap, approve quickly."""

from __future__ import annotations

import json
from datetime import date, timedelta
from typing import Any
from unittest import mock

import pytest
from django.core.cache import cache
from django.utils import timezone
from rest_framework.test import APIClient

from accounts.models import MemberProfile, RoleAssignment
from accounts.services.roles import assign_role
from accounts.tests.test_member_register import _person
from core.models import HistoryEntry
from events import models as m
from events.services import volunteers
from events.services.current import today

pytestmark = pytest.mark.django_db
Role = RoleAssignment.Role


@pytest.fixture(autouse=True)
def _clean_cache():  # noqa: ANN202
    cache.clear()
    yield
    cache.clear()


@pytest.fixture
def event() -> m.Festival:
    start = today() + timedelta(days=10)
    return m.Festival.objects.create(
        title="Fair",
        slug="fair",
        is_published=True,
        start_date=start,
        end_date=start + timedelta(1),
    )


@pytest.fixture
def boss() -> tuple[APIClient, MemberProfile]:
    return _person("boss@example.test", "Boss", Role.ADMIN)


def _offer(client: APIClient, *tasks: str, half_days: tuple[str, ...] = ()) -> Any:
    body = {"tasks": list(tasks), "half_days": list(half_days)}
    return client.put("/api/v1/festivals/fair/volunteer/", body, format="json")


def _decide(client: APIClient, decision: str, *ids: Any) -> Any:
    body = {"ids": [str(i) for i in ids], "decision": decision}
    return client.post("/api/v1/festivals/fair/volunteers/decide/", body, format="json")


def _row() -> m.VolunteerRequest:
    return m.VolunteerRequest.objects.get()


def test_visitor_sees_the_tasks_but_must_sign_in_to_offer(event) -> None:  # noqa: ANN001
    res = APIClient().get("/api/v1/festivals/fair/volunteer/")
    assert res.status_code == 200
    assert res.json() == {
        "offered": ["SCORER", "MEDIA", "HELP"],
        "title": "Fair",
        "title_hi": "",
        "start_date": str(event.start_date),
        "days": 2,
        "status": "",
        "tasks": [],
        "approved_tasks": [],
        "half_days": [],
        "plays": [],
        "group_link": "",
        "ask_parents": False,
    }
    assert "no-store" in res["Cache-Control"]
    assert _offer(APIClient(), "SCORER").status_code in (401, 403)
    assert not m.VolunteerRequest.objects.exists()


def test_hidden_event_is_not_found(event) -> None:  # noqa: ANN001
    event.is_published = False
    event.save()
    client, _ = _person("a@example.test", "Asha")
    assert client.get("/api/v1/festivals/fair/volunteer/").status_code == 404
    assert _offer(client, "HELP").status_code == 404


def test_offer_change_and_take_back(event) -> None:  # noqa: ANN001
    client, _ = _person("a@example.test", "Asha")
    for _ in range(2):  # A repeated tap makes no second request.
        res = _offer(client, "MEDIA", "SCORER", half_days=("2A", "1M"))
        assert res.status_code == 200
    assert res.json()["tasks"] == ["SCORER", "MEDIA"]
    assert res.json()["half_days"] == ["1M", "2A"]
    assert res.json()["status"] == "WAITING"
    assert m.VolunteerRequest.objects.count() == 1
    assert _offer(client, "SCORER", half_days=("3M",)).json()["code"] == "bad_half_day"
    assert _offer(client, "COOK").status_code == 400
    assert _offer(client).json()["status"] == ""
    assert not m.VolunteerRequest.objects.exists()


def test_only_organizers_see_and_decide(event, boss) -> None:  # noqa: ANN001
    asha, _ = _person("a@example.test", "Asha")
    _offer(asha, "SCORER")
    scorer, _ = _person("s@example.test", "Scorer", Role.JOURNALIST)
    other_event = m.Festival.objects.create(title="Other", slug="other")
    elsewhere, person = _person("e@example.test", "Elsewhere")
    assign_role(person, Role.EVENT_ADMIN, scope_festival_id=other_event.pk)
    for client in (APIClient(), asha, scorer, elsewhere):
        assert client.get("/api/v1/festivals/fair/volunteers/").status_code in (401, 403)
        assert _decide(client, "APPROVE", _row().pk).status_code in (401, 403)
        res = client.put("/api/v1/festivals/fair/volunteers/tasks/", {"tasks_off": []}, "json")
        assert res.status_code in (401, 403)
    assert _row().status == "WAITING"
    assert boss[0].get("/api/v1/festivals/fair/volunteers/").json()["waiting"] == 1


def test_approval_gives_no_role_and_is_recorded(event, boss) -> None:  # noqa: ANN001
    asha, profile = _person("a@example.test", "Asha")
    _offer(asha, "SCORER")
    assert _decide(boss[0], "APPROVE", _row().pk).json()["waiting"] == 0
    assert asha.get("/api/v1/festivals/fair/volunteer/").json()["approved_tasks"] == ["SCORER"]
    assert not RoleAssignment.objects.filter(member=profile).exists()
    entry = HistoryEntry.objects.get(action="volunteer.approve")
    assert (entry.actor_id, entry.target_label) == (boss[1].pk, "Asha")


def test_list_shows_what_is_needed_and_nothing_private(event, boss) -> None:  # noqa: ANN001
    asha, profile = _person("secret@example.test", "Asha")
    born = date(today().year - 40, 3, 4)
    MemberProfile.objects.filter(pk=profile.pk).update(
        phone="9876543210",
        date_of_birth=born,
        father_or_spouse_name="Private Father",
        district="Private District",
        village_unit="Green Village",
    )
    game = m.ActivityModule.objects.create(festival=event, name="Ball", template_type="CULTURAL")
    solo = m.EventCategory.objects.create(module=game, name="Solo")
    pair = m.EventCategory.objects.create(module=game, name="Pair")
    m.EventRegistration.objects.create(category=solo, member=profile)
    game2 = m.ActivityModule.objects.create(festival=event, name="Rope", template_type="CULTURAL")
    group = m.EventCategory.objects.create(module=game2, name="Teams")
    team = m.Team.objects.create(category=group, name="Reds")
    m.TeamMember.objects.create(team=team, member=profile)
    m.EventRegistration.objects.create(category=group, team=team)
    gone = m.EventRegistration.objects.create(category=pair, member=profile)
    gone.status = "WITHDRAWN"
    gone.save()
    _offer(asha, "HELP")
    res = boss[0].get("/api/v1/festivals/fair/volunteers/")
    [person] = res.json()["people"]
    assert person["village_unit"] == "Green Village"
    assert [p["name"] for p in person["plays"]] == ["Ball", "Rope"]
    assert (person["under_18"], person["age_known"]) == (False, True)
    assert set(person) == {
        "id", "name", "name_hi", "village_unit", "village_unit_hi", "tasks", "approved_tasks",
        "half_days", "status", "plays", "under_18", "age_known", "is_me",
        "controls",
    }  # fmt: skip
    text = res.content.decode() + asha.get("/api/v1/festivals/fair/volunteer/").content.decode()
    for private in ("9876543210", "secret@", str(born), "Private Father", "Private District"):
        assert private not in text
    assert "no-store" in res["Cache-Control"]
    # The public event page only says that volunteers are welcome.
    public = APIClient().get("/api/v1/festivals/fair/").json()
    assert public["volunteers_open"] is True
    assert "Asha" not in json.dumps(public)


def test_under_18_is_told_without_the_age(event, boss) -> None:  # noqa: ANN001
    for n, (years, group) in enumerate([(15, ""), (None, "UNDER_16"), (None, ""), (30, "")]):
        client, profile = _person(f"p{n}@example.test", f"P{n}")
        born = date(today().year - years, 1, 1) if years else None
        MemberProfile.objects.filter(pk=profile.pk).update(date_of_birth=born, age_group=group)
        _offer(client, "HELP")
    people = boss[0].get("/api/v1/festivals/fair/volunteers/").json()["people"]
    seen = [(p["name"], p["under_18"], p["age_known"]) for p in people]
    assert seen == [
        ("P0", True, True),
        ("P1", True, True),
        ("P2", False, False),
        ("P3", False, True),
    ]


def test_undo_brings_back_the_state_before(event, boss) -> None:  # noqa: ANN001
    asha, _ = _person("a@example.test", "Asha")
    _offer(asha, "SCORER")
    pk = _row().pk
    for decision, status in (("APPROVE", "APPROVED"), ("DECLINE", "DECLINED")):
        _decide(boss[0], decision, pk)
        assert _row().status == status
        _decide(boss[0], "UNDO", pk)
        assert (_row().status, _row().approved_tasks) == ("WAITING", [])
    _decide(boss[0], "UNDO", pk)  # Nothing left to undo.
    assert _row().status == "WAITING"


def test_declined_person_cannot_ask_again_but_can_be_approved_later(event, boss) -> None:  # noqa: ANN001
    asha, _ = _person("a@example.test", "Asha")
    _offer(asha, "SCORER")
    _decide(boss[0], "DECLINE", _row().pk)
    res = _offer(asha, "MEDIA")
    assert (res.status_code, res.json()["code"]) == (409, "already_answered")
    _decide(boss[0], "APPROVE", _row().pk)
    assert _row().status == "APPROVED"


def test_new_task_after_approval_waits_and_keeps_the_first_yes(event, boss) -> None:  # noqa: ANN001
    asha, _ = _person("a@example.test", "Asha")
    _offer(asha, "SCORER")
    _decide(boss[0], "APPROVE", _row().pk)
    _offer(asha, "SCORER", half_days=("1M",))  # Another time is not a new question.
    assert _row().status == "APPROVED"
    _offer(asha, "SCORER", "MEDIA")
    assert (_row().status, _row().approved_tasks) == ("WAITING", ["SCORER"])
    _offer(asha, "SCORER")  # Taken back: nothing is waiting.
    assert _row().status == "APPROVED"
    _offer(asha, "SCORER", "MEDIA")
    _decide(boss[0], "DECLINE", _row().pk)
    assert (_row().status, _row().approved_tasks) == ("APPROVED", ["SCORER"])


def test_tasks_nobody_is_needed_for(event, boss) -> None:  # noqa: ANN001
    asha, _ = _person("a@example.test", "Asha")
    _offer(asha, "MEDIA")
    url = "/api/v1/festivals/fair/volunteers/tasks/"
    assert boss[0].put(url, {"tasks_off": ["MEDIA"]}, "json").json()["tasks_off"] == ["MEDIA"]
    assert "MEDIA" not in asha.get("/api/v1/festivals/fair/volunteer/").json()["offered"]
    assert _offer(asha, "MEDIA", "HELP").status_code == 200  # What was offered before stays.
    ravi, _ = _person("r@example.test", "Ravi")
    assert _offer(ravi, "MEDIA").json()["code"] == "task_closed"
    boss[0].put(url, {"tasks_off": list(volunteers.Task.values)}, "json")
    assert APIClient().get("/api/v1/festivals/fair/").json()["volunteers_open"] is False


def test_a_task_of_before_can_be_read_but_not_offered(event, boss) -> None:  # noqa: ANN001
    asha, person = _person("a@example.test", "Asha")
    m.VolunteerRequest.objects.create(
        festival=event, member=person, tasks=["STAGE", "PLACE"], asked_at=timezone.now()
    )
    assert asha.get("/api/v1/festivals/fair/volunteer/").json()["tasks"] == ["STAGE", "PLACE"]
    [listed] = boss[0].get("/api/v1/festivals/fair/volunteers/").json()["people"]
    assert listed["tasks"] == ["STAGE", "PLACE"]
    _decide(boss[0], "APPROVE", _row().pk)
    assert _row().status == "APPROVED"
    ravi, _ = _person("r@example.test", "Ravi")
    for task in ("STAGE", "PLACE"):
        assert _offer(ravi, task).json()["code"] == "task_closed"


def test_closed_after_the_event_but_can_be_taken_back(event) -> None:  # noqa: ANN001
    asha, _ = _person("a@example.test", "Asha")
    _offer(asha, "HELP")
    event.start_date = event.end_date = today() - timedelta(days=1)
    event.save()
    assert _offer(asha, "HELP", "MEDIA").json()["code"] == "task_closed"
    assert _offer(asha).status_code == 200
    assert not m.VolunteerRequest.objects.exists()


def test_list_needs_few_queries(event, boss, django_assert_max_num_queries) -> None:  # noqa: ANN001
    for n in range(12):
        profile = MemberProfile.objects.create(full_name=f"P{n}")
        volunteers.offer(event, profile, ["HELP"], [])
    with django_assert_max_num_queries(12):
        assert boss[0].get("/api/v1/festivals/fair/volunteers/").json()["waiting"] == 12


# ---- Alerts ----


def _phone(event: m.Festival, person: MemberProfile, language: str = "en") -> None:
    m.PushSubscription.objects.create(
        festival=event,
        member=person,
        endpoint=f"https://push.test/{person.full_name}",
        p256dh="k",
        auth="a",
        language=language,
    )


def _sent(sender: mock.MagicMock) -> list[tuple[str, str, str]]:
    out = []
    for call in sender.call_args_list:
        data = json.loads(call.kwargs["data"])
        to = call.kwargs["subscription_info"]["endpoint"].rsplit("/", 1)[1]
        out.append((to, data["title"], data["url"]))
    sender.reset_mock()
    return out


def test_alerts(event, boss, django_capture_on_commit_callbacks) -> None:  # noqa: ANN001
    asha, asha_p = _person("a@example.test", "Asha")
    ravi, ravi_p = _person("r@example.test", "Ravi")
    mina, mina_p = _person("m@example.test", "Mina")
    _phone(event, boss[1])
    _phone(event, asha_p, "hi")
    _phone(event, ravi_p)
    run = lambda: django_capture_on_commit_callbacks(execute=True)  # noqa: E731
    staff_page = "/work/events/fair/roles"
    with mock.patch("pywebpush.webpush") as sender:
        with run():
            _offer(asha, "SCORER")
        # Who only wants to score is found on the page of the scorers.
        scorers = "/events/fair/schedule?scorer=asked"
        assert _sent(sender) == [("Boss", "Asha wants to help", scorers)]
        with run():  # Two more within 15 minutes: no alert each.
            _offer(ravi, "HELP")
            _offer(mina, "HELP")
        assert _sent(sender) == []
        with run():
            volunteers.tell_organizers(event)
        assert _sent(sender) == []
        cache.delete(f"moc_community:volunteers-told:{event.pk}")  # 15 minutes later
        with run():  # Anyone who opens the live page sets it off.
            assert APIClient().get("/api/v1/festivals/fair/live/").status_code == 200
        assert _sent(sender) == [("Boss", "3 people want to help", staff_page)]
        with run():
            volunteers.tell_organizers(event)
        assert _sent(sender) == []

        rows = {r.member_id: r.pk for r in m.VolunteerRequest.objects.all()}
        with run():
            _decide(boss[0], "APPROVE", rows[asha_p.pk])
            _decide(boss[0], "DECLINE", rows[ravi_p.pk])  # A no sends nothing.
        page = "/hi/events/fair/volunteer"
        assert _sent(sender) == [("Asha", "धन्यवाद, आप टीम में हैं", page)]
        with run():  # Approved by mistake and undone in time.
            _decide(boss[0], "APPROVE", rows[ravi_p.pk])
            _decide(boss[0], "UNDO", rows[ravi_p.pk])
        assert _sent(sender) == []
        with run():
            _offer(asha)
        assert _sent(sender) == [("Boss", "Asha cannot help any more", staff_page)]


def test_start_fresh_deletes_requests() -> None:
    from events.services.clean_up import ADDED_TO_EVENT

    assert (m.VolunteerRequest, "festival") in ADDED_TO_EVENT
