"""Spec 053: the public links of channel and group, and the link of the volunteers' group, which is
private unless it is the same group."""

from __future__ import annotations

import json
from datetime import date
from unittest import mock

import pytest
from rest_framework.test import APIClient

from accounts.models import RoleAssignment
from accounts.services.roles import assign_role
from accounts.tests.test_member_register import _person
from core.models import HistoryEntry, SiteSettings
from core.whatsapp import LinkError, channel_link, group_link
from events import models as m
from events.services import volunteers
from events.services.current import today
from events.tests.control_client import make_admin, make_event
from events.tests.test_volunteers import (  # noqa: F401
    _clean_cache,
    _decide,
    _offer,
    _phone,
    _sent,
    boss,
    event,
)

pytestmark = pytest.mark.django_db
Role = RoleAssignment.Role
CHANNEL = "https://whatsapp.com/channel/0029VaTestTestTest1234"
CODE = "TestGroupCode1234567AB"
GROUP = f"https://chat.whatsapp.com/{CODE}"
SITE = "/api/v1/site/"
URL = "/api/v1/festivals/fair/volunteers/group/"
MINE = "/api/v1/festivals/fair/volunteer/"


@pytest.mark.parametrize(
    "raw",
    [CHANNEL, f"  {CHANNEL}/ ", f"{CHANNEL}?utm=x#y", CHANNEL.replace("//", "//www."),
     CHANNEL.removeprefix("https://")],
)  # fmt: skip
def test_channel_link_is_cleaned(raw: str) -> None:
    assert channel_link(raw) == CHANNEL


@pytest.mark.parametrize("raw", [GROUP, f"{GROUP}?mode=ac_t", f"chat.whatsapp.com/invite/{CODE}"])
def test_group_link_is_cleaned(raw: str) -> None:
    assert group_link(raw) == GROUP


@pytest.mark.parametrize(
    "raw",
    [
        "hello", "javascript:alert(1)", "http://whatsapp.com/channel/0029VaTestTestTest1234",
        "https://whatsapp.com.evil.test/channel/0029VaTestTestTest1234",
        "https://evil.test/?https://chat.whatsapp.com/TestGroupCode1234567AB",
        "https://whatsapp.com@evil.test/channel/0029VaTestTestTest1234",
        "https://chat.whatsapp.com/", "https://whatsapp.com/channel/", "https://[bad",
        'https://chat.whatsapp.com/Test"onclick=alert(1)', "https://wa.me/911234567890",
    ],
)  # fmt: skip
def test_other_links_are_refused(raw: str) -> None:
    for check, code in ((channel_link, "bad_channel"), (group_link, "bad_group")):
        with pytest.raises(LinkError) as err:
            check(raw)
        assert err.value.code == code


@pytest.mark.parametrize(
    ("field", "right", "other", "says"),
    [
        ("whatsapp_channel", CHANNEL, GROUP, "group link"),
        ("whatsapp_group", GROUP, CHANNEL, "channel link"),
    ],
)
def test_public_links_in_the_site_settings(field: str, right: str, other: str, says: str) -> None:
    admin, _ = _person("admin@example.test", "Admin", Role.ADMIN)
    assert APIClient().get(SITE).json()[field] == ""
    res = admin.patch(SITE, {field: f"{right}?x=1"}, format="json")
    assert res.json()[field] == right
    for raw, reason in ((other, says), ("hello", "It starts with https://")):
        res = admin.patch(SITE, {field: raw}, format="json")
        assert res.status_code == 400
        assert reason in res.content.decode()
    assert APIClient().get(SITE).json()[field] == right
    helper, _ = make_admin(make_event(0))
    for client in (APIClient(), helper):
        assert client.patch(SITE, {field: ""}, format="json").status_code in (401, 403)
    assert admin.patch(SITE, {field: ""}, format="json").status_code == 200
    assert getattr(SiteSettings.load(), field) == ""


def test_one_group_may_be_for_everybody_and_for_the_volunteers(event, boss) -> None:  # noqa: ANN001, F811
    """ADR 0031: saved in both places in any order, and such a group leaves nobody out."""
    admin, _ = _person("admin@example.test", "Admin", Role.ADMIN)
    kid, kid_p = _person("k@example.test", "Kid")
    kid_p.age_group = "UNDER_16"
    kid_p.save()
    _offer(kid, "HELP")
    _decide(boss[0], "APPROVE", m.VolunteerRequest.objects.get().pk)

    def seen() -> tuple[str, bool]:
        answer = kid.get(MINE).json()
        return answer["group_link"], answer["ask_parents"]

    boss[0].put(URL, {"link": GROUP}, "json")
    assert seen() == ("", True)
    form = {"whatsapp_channel": CHANNEL, "whatsapp_group": f"{GROUP}?x=1"}
    res = admin.patch(SITE, form, format="json")
    assert (res.status_code, res.json()["whatsapp_channel"]) == (200, CHANNEL)
    assert APIClient().get(SITE).json()["whatsapp_group"] == GROUP
    assert seen() == (GROUP, False)

    # Once everybody has another group, that of the volunteers is private again.
    other = "https://chat.whatsapp.com/OtherGroupCode1234567"
    assert admin.patch(SITE, {"whatsapp_group": other}, format="json").status_code == 200
    assert seen() == ("", True)
    assert CODE not in APIClient().get(SITE).content.decode()
    # The other way round: first for everybody, then for the volunteers.
    res = boss[0].put(URL, {"link": other}, "json")
    assert (res.status_code, res.json()["group_link"]) == (200, other)
    assert seen() == (other, False)


def test_only_organizers_save_the_group(event, boss) -> None:  # noqa: ANN001, F811
    asha, _ = _person("a@example.test", "Asha")
    helper, _ = make_admin(event)
    for client in (APIClient(), asha, helper):
        assert client.put(URL, {"link": GROUP}, "json").status_code in (401, 403)
    for raw, code in ((CHANNEL, "group_is_channel"), ("hello", "bad_group")):
        res = boss[0].put(URL, {"link": raw}, "json")
        assert (res.status_code, res.json()["code"]) == (400, code)
    event.refresh_from_db()
    assert event.volunteer_group_link == ""
    res = boss[0].put(URL, {"link": f"{GROUP}?mode=x"}, "json")
    assert res.json()["group_link"] == GROUP
    assert "no-store" in res["Cache-Control"]
    # The history says that it changed, never the link.
    entry = HistoryEntry.objects.get(action="volunteer.group")
    assert entry.changes == {"volunteer_group_link": "changed"}
    assert boss[0].put(URL, {"link": ""}, "json").json()["group_link"] == ""


def test_group_link_only_for_approved_adults(event, boss) -> None:  # noqa: ANN001, F811
    boss[0].put(URL, {"link": GROUP}, "json")
    people = {}
    for name, years in (
        ("approved", 30), ("unknown", None), ("waiting", 30), ("declined", 30), ("removed", 30),
        ("child", 15), ("member", 30), ("scorer", 30),
    ):  # fmt: skip
        client, profile = _person(f"{name}@example.test", name)
        # The client keeps this same object, so it is changed itself and not only its row.
        profile.date_of_birth = date(today().year - years, 1, 1) if years else None
        profile.save()
        people[name] = (client, profile)
        if name not in ("member", "scorer"):
            _offer(client, "HELP")
    assign_role(people["scorer"][1], Role.ADMIN)
    ids = {r.member.full_name: r.pk for r in m.VolunteerRequest.objects.select_related("member")}
    yes = [ids[n] for n in ("approved", "unknown", "removed", "child")]
    _decide(boss[0], "APPROVE", *yes)
    _decide(boss[0], "DECLINE", ids["declined"], ids["removed"])

    seen = {name: client.get(MINE).json()["group_link"] for name, (client, _) in people.items()}
    assert seen.pop("approved") == seen.pop("unknown") == GROUP
    assert set(seen.values()) == {""}
    assert APIClient().get(MINE).json()["group_link"] == ""
    asks = {name for name, (c, _) in people.items() if c.get(MINE).json()["ask_parents"]}
    assert asks == {"child"}

    # Nowhere else, also not for the people who may have it.
    clients = [APIClient(), people["approved"][0], people["member"][0], people["scorer"][0]]
    pages = [
        "home/", "site/", "festivals/", "festivals/fair/", "festivals/fair/live/",
        "festivals/fair/sections/", "me/", "sync/pull/", "festivals/current/",
    ]  # fmt: skip
    found = 0
    for client in clients:
        for page in pages:
            res = client.get(f"/api/v1/{page}")
            found += res.status_code == 200
            assert CODE not in res.content.decode(), page
    assert found >= 20
    assert CODE not in json.dumps(list(HistoryEntry.objects.values_list("changes", flat=True)))

    # A new task that waits keeps the group; taking everything back ends it.
    approved = people["approved"][0]
    assert _offer(approved, "HELP", "MEDIA").json()["group_link"] == GROUP
    assert _offer(approved).json()["group_link"] == ""


@pytest.mark.parametrize("for_all", [False, True])
def test_alerts_for_the_group(event, boss, django_capture_on_commit_callbacks, for_all) -> None:  # noqa: ANN001, F811
    """The group for everybody is for every age, and nobody has to be taken out of it (ADR 0031)."""
    if for_all:
        SiteSettings(whatsapp_group=GROUP).save()
    asha, asha_p = _person("a@example.test", "Asha")
    ravi, ravi_p = _person("r@example.test", "Ravi")
    kid, kid_p = _person("k@example.test", "Kid")
    kid_p.age_group = "UNDER_16"
    kid_p.save()
    for client in (asha, ravi, kid):
        _offer(client, "HELP")
    ids = {r.member_id: r.pk for r in m.VolunteerRequest.objects.all()}
    _decide(boss[0], "APPROVE", ids[asha_p.pk], ids[kid_p.pk])
    for person in (boss[1], asha_p, ravi_p, kid_p):
        _phone(event, person)
    run = lambda: django_capture_on_commit_callbacks(execute=True)  # noqa: E731
    with mock.patch("pywebpush.webpush") as sender:
        with run():
            boss[0].put(URL, {"link": GROUP}, "json")
        told = ["Asha", "Kid"] if for_all else ["Asha"]
        title = volunteers.TEXTS["en"]["group"]
        assert sorted(_sent(sender)) == [(n, title, "/events/fair/volunteer") for n in told]
        with run():  # Another link, and removed and saved again: no second alert.
            for link in (f"{GROUP}9", "", GROUP):
                assert boss[0].put(URL, {"link": link}, "json").status_code == 200
        assert _sent(sender) == []
        with run():
            _offer(asha)
        assert [json.loads(c.kwargs["data"])["body"] for c in sender.call_args_list] == [
            "" if for_all else volunteers.TEXTS["en"]["gone_group"]
        ]
        sender.reset_mock()
        with run():
            _offer(kid)
        assert [json.loads(c.kwargs["data"])["body"] for c in sender.call_args_list] == [""]
