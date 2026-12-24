"""Spec 064: photos of participants. Made-up people only."""

from __future__ import annotations

import io
import threading
import uuid
from datetime import timedelta
from pathlib import Path
from typing import Any

import pytest
from django.core.cache import cache
from django.db import connections
from PIL import Image
from rest_framework.test import APIClient

from accounts.models import GuardianLink, MemberProfile, RoleAssignment
from accounts.services.guests import merge_guest_into_profile
from accounts.services.person_numbers import person_number
from accounts.tests.test_member_register import _person
from core.models import HistoryEntry
from events import models as m
from events.services import clean_up, entry_photos, needs
from events.tests.control_client import make_admin, make_event
from events.tests.test_news import _photo
from events.tests.test_stage import make_songs

pytestmark = pytest.mark.django_db
FAIR = "/api/v1/festivals/fair/"
SECRETS = ("+919876500011", "Secret Father", "Secret District", "2015-04-03", "fan@example.test")


@pytest.fixture(autouse=True)
def _apart(settings, tmp_path):  # noqa: ANN001, ANN202
    settings.MEDIA_ROOT = tmp_path
    cache.clear()
    yield
    cache.clear()


@pytest.fixture
def event() -> m.Festival:
    return make_event(0)


@pytest.fixture
def songs(event: m.Festival) -> list[m.EventRegistration]:
    _, rows = make_songs(event)
    for row in rows:
        card = row.member
        card.phone, card.father_or_spouse_name = "+919876500011", "Secret Father"
        card.district, card.date_of_birth = "Secret District", "2015-04-03"
        card.save()
    return rows


@pytest.fixture
def fan() -> APIClient:
    return _person("fan@example.test", "Fan One")[0]


def add(client: APIClient, entry: m.EventRegistration, side: int = 1200, **more: Any) -> Any:
    body = {"id": str(uuid.uuid4()), "entry": str(entry.pk), "photo": _photo(side), **more}
    return client.post(f"{FAIR}photos/", body, format="multipart")


def look(client: APIClient, entry: m.EventRegistration) -> dict[str, Any]:
    res = client.get(f"{FAIR}people/{person_number(entry.member)}/photos/")
    assert res.status_code == 200, res.content
    return res.json()


def seen(client: APIClient, entry: m.EventRegistration) -> list[str]:
    return [p["id"] for e in look(client, entry)["entries"] for p in e["photos"]]


def one(photo_id: str) -> str:
    return f"/api/v1/entry-photos/{photo_id}/"


def files(tmp_path: Path) -> list[Path]:
    return [p for p in tmp_path.rglob("*") if p.is_file()]


def choices(client: APIClient) -> list[dict[str, Any]]:
    res = client.get(f"{FAIR}photos/choices/")
    assert res.status_code == 200
    return res.json()


def stop(client: APIClient, kind: str, target: Any = None, on: bool = True) -> Any:
    body = {"kind": kind, "on": on, **({"target": str(target)} if target else {})}
    return client.post(f"{FAIR}photos/stops/", body, format="json")


def test_a_visitor_sees_a_new_photo_at_once_and_nothing_private(songs, fan, tmp_path) -> None:  # noqa: ANN001
    res = add(fan, songs[0])
    assert res.status_code == 201
    visitor = APIClient()
    page = visitor.get(f"{FAIR}people/{person_number(songs[0].member)}/photos/")
    entry = page.json()["entries"][0]
    assert entry["photos"] == [
        {"id": res.json()["id"], "can_remove": False, "added_by": "", "added_by_id": None}
    ]
    assert page.json()["is_admin"] is False
    text = page.content.decode()
    assert not [s for s in (*SECRETS, "Fan One") if s in text]

    for size, longest in (("", 1200), ("?size=small", 640)):
        picture = visitor.get(one(res.json()["id"]) + size)
        data = b"".join(picture.streaming_content)
        assert b"SECRET PLACE" not in data
        assert max(Image.open(io.BytesIO(data)).size) == longest
        assert picture["Cache-Control"] == "private, max-age=60, must-revalidate"
        again = visitor.get(one(res.json()["id"]) + size, HTTP_IF_NONE_MATCH=picture["ETag"])
        assert again.status_code == 304
    # The names of the files say nothing about the person.
    names = [p.relative_to(tmp_path).as_posix() for p in files(tmp_path)]
    assert len(names) == 2
    assert all(n.startswith("private/entries/") for n in names)
    assert str(songs[0].pk) not in " ".join(names)


def test_only_signed_in_people_add(songs) -> None:  # noqa: ANN001
    assert add(APIClient(), songs[0]).status_code in (401, 403)
    assert not m.EntryPhoto.objects.exists()


def test_the_same_photo_sent_again_is_there_once(songs, fan, tmp_path) -> None:  # noqa: ANN001
    same = str(uuid.uuid4())
    assert add(fan, songs[0], id=same).status_code == 201
    assert add(fan, songs[0], id=same).status_code == 200
    assert m.EntryPhoto.objects.count() == 1
    assert len(files(tmp_path)) == 2
    other = _person("other@example.test", "Other")[0]
    assert add(other, songs[0], id=same).json()["code"] == "already_used"


def test_limits_for_a_person_and_an_entry(songs, fan, monkeypatch) -> None:  # noqa: ANN001
    monkeypatch.setattr(entry_photos, "MAX_OF_PERSON", 2)
    monkeypatch.setattr(entry_photos, "MAX_OF_ENTRY", 3)
    other = _person("other@example.test", "Other")[0]
    assert [add(fan, songs[0], 60).status_code for _ in range(3)] == [201, 201, 409]
    assert look(fan, songs[0])["entries"][0]["why_not"] == "your_limit"
    assert add(fan, songs[1], 60).status_code == 201
    assert add(other, songs[0], 60).status_code == 201
    assert add(other, songs[0], 60).json()["code"] == "entry_full"


@pytest.mark.parametrize(("days", "why"), [(3, "not_yet"), (-9, "event_over")])
def test_only_from_the_first_day_until_the_event_is_finished(songs, fan, days, why) -> None:  # noqa: ANN001
    fair = m.Festival.objects.get(slug="fair")
    fair.start_date += timedelta(days=days)
    fair.end_date = fair.start_date
    fair.save()
    assert add(fan, songs[0]).json()["code"] == why
    assert look(fan, songs[0])["entries"][0]["why_not"] == why


def test_what_is_not_a_photo_is_refused_and_leaves_nothing(songs, fan, tmp_path) -> None:  # noqa: ANN001
    bad = io.BytesIO(b"no photo")
    bad.name = "a.jpg"
    res = add(fan, songs[0], photo=bad)
    assert (res.status_code, res.json()["code"]) == (400, "invalid_image")
    assert not files(tmp_path)


def test_a_match_entry_gets_no_photos(event, fan) -> None:  # noqa: ANN001
    _, (entry, *_) = make_songs(event, "Hoops", template_type="WIN_DRAW_LOSS")
    assert add(fan, entry).status_code == 404
    assert look(fan, entry)["entries"] == []


def test_a_report_hides_at_once_and_an_admin_decides(event, songs, fan) -> None:  # noqa: ANN001
    boss = make_admin(event)[0]
    pk = add(fan, songs[0]).json()["id"]
    visitor = APIClient()
    assert visitor.post(f"{one(pk)}report/").status_code == 204
    assert seen(visitor, songs[0]) == []
    assert visitor.get(one(pk)).status_code == 404
    assert fan.get(one(pk)).status_code == 404
    assert boss.get(one(pk)).status_code == 200
    assert [n["count"] for n in needs.needs_of(event) if n["kind"] == "PHOTOS"] == [1]
    row = boss.get(f"{FAIR}photos/desk/").json()["reported"][0]
    assert (row["id"], row["added_by"], row["is_shown"]) == (pk, "Fan One", False)

    # Nobody but an admin decides.
    assert fan.get(f"{FAIR}photos/desk/").status_code == 403
    url = f"{one(pk)}decide/"
    assert fan.post(url, {"decision": "SHOW"}, format="json").status_code == 403
    assert boss.post(url, {"decision": "SHOW"}, format="json").json()["reported"] == []
    assert seen(visitor, songs[0]) == [pk]
    # Looked at by an admin: the next report asks, and hides nothing.
    visitor.post(f"{one(pk)}report/")
    assert seen(visitor, songs[0]) == [pk]
    assert boss.get(f"{FAIR}photos/desk/").json()["reported"][0]["is_shown"] is True
    answer = boss.post(url, {"decision": "HIDE"}, format="json").json()
    assert [r["id"] for r in answer["hidden"]] == [pk]
    assert seen(visitor, songs[0]) == []
    assert not [n for n in needs.needs_of(event) if n["kind"] == "PHOTOS"]


def test_who_can_remove_and_the_files_go(  # noqa: ANN201
    event,  # noqa: ANN001
    songs,  # noqa: ANN001
    fan,  # noqa: ANN001
    tmp_path,  # noqa: ANN001
    django_capture_on_commit_callbacks,  # noqa: ANN001
):
    stranger = _person("stranger@example.test", "Stranger")[0]
    parent, card = _person("parent@example.test", "Parent")
    GuardianLink.objects.create(guardian=card, child=songs[0].member)
    for client in (fan, parent, make_admin(event)[0]):
        pk = add(fan, songs[0], 80).json()["id"]
        assert stranger.delete(one(pk)).status_code == 403
        assert APIClient().delete(one(pk)).status_code in (401, 403)
        mine = look(client, songs[0])["entries"][0]["photos"]
        assert [p["can_remove"] for p in mine] == [True]
        with django_capture_on_commit_callbacks(execute=True):
            assert client.delete(one(pk)).status_code == 204
        assert APIClient().get(one(pk)).status_code == 404
        assert not files(tmp_path)
    assert HistoryEntry.objects.filter(action="photo.remove").count() == 3


def test_adding_can_be_switched_off(event, songs, fan) -> None:  # noqa: ANN001
    boss = make_admin(event)[0]
    old = add(fan, songs[0], 80).json()["id"]
    assert stop(fan, "EVENT").status_code == 403
    for kind, target in (("EVENT", None), ("PROGRAMME", songs[0].category_id)):
        assert stop(boss, kind, target).status_code == 200
        assert stop(boss, kind, target).status_code == 200  # Twice is the same.
        assert add(fan, songs[0], 80).json()["code"] == "no_photos_here"
        assert seen(APIClient(), songs[0]) == [old]
        stop(boss, kind, target, on=False)
        assert not m.PhotoStop.objects.exists()
    # A participant who wants none: what is there is hidden too, and others are not concerned.
    stop(boss, "ENTRY", songs[0].pk)
    assert seen(APIClient(), songs[0]) == []
    assert APIClient().get(one(old)).status_code == 404
    assert add(fan, songs[0], 80).json()["code"] == "no_photos_here"
    assert add(fan, songs[1], 80).status_code == 201
    stop(boss, "ENTRY", songs[0].pk, on=False)
    assert seen(APIClient(), songs[0]) == [old]


def test_one_person_is_stopped_with_all_their_photos(event, songs, fan) -> None:  # noqa: ANN001
    boss = make_admin(event)[0]
    other = _person("other@example.test", "Other")[0]
    good = add(other, songs[0], 80).json()["id"]
    bad = [add(fan, s, 80).json()["id"] for s in songs[:2]]
    person = MemberProfile.objects.get(full_name="Fan One")
    answer = stop(boss, "PERSON", person.pk).json()
    assert [p["name"] for p in answer["people"]] == ["Fan One"]
    assert (seen(APIClient(), songs[0]), seen(APIClient(), songs[1])) == ([good], [])
    assert APIClient().get(one(bad[0])).status_code == 404
    refused = add(fan, songs[2], 80)
    assert (refused.status_code, refused.json()["code"]) == (403, "you_are_stopped")
    stop(boss, "PERSON", person.pk, on=False)
    assert seen(APIClient(), songs[1]) == [bad[1]]
    # An id of somebody who added nothing here tells no name.
    quiet = _person("quiet@example.test", "Quiet")[1]
    assert stop(boss, "PERSON", quiet.pk).status_code == 404


def test_a_photo_moves_to_the_right_person(event, songs, fan) -> None:  # noqa: ANN001
    pk = add(fan, songs[0], 80).json()["id"]
    boss = make_admin(event)[0]
    body = {"decision": "MOVE", "entry": str(songs[1].pk)}
    assert boss.post(f"{one(pk)}decide/", body, format="json").status_code == 200
    assert (seen(fan, songs[0]), seen(fan, songs[1])) == ([], [pk])
    body["entry"] = str(uuid.uuid4())
    assert boss.post(f"{one(pk)}decide/", body, format="json").json()["code"] == "entry_gone"


def test_a_withdrawn_entry_hides_its_photos(songs, fan) -> None:  # noqa: ANN001
    pk = add(fan, songs[0], 80).json()["id"]
    songs[0].status = "WITHDRAWN"
    songs[0].save()
    assert APIClient().get(one(pk)).status_code == 404
    assert look(fan, songs[0])["entries"] == []
    assert add(fan, songs[0], 80).json()["code"] == "entry_gone"


def test_a_team_has_one_set_shown_with_each_member(event, songs, fan) -> None:  # noqa: ANN001
    group = songs[0].category
    team = m.Team.objects.create(category=group, name="Dancers")
    for row in songs[:2]:
        m.TeamMember.objects.create(team=team, member=row.member)
    entry = m.EventRegistration.objects.create(category=group, team=team)
    pk = add(fan, entry, 80).json()["id"]
    assert [seen(fan, s) for s in songs] == [[pk], [pk], []]
    team_row = next(c for c in choices(APIClient()) if c["name"] == "Dancers")
    assert team_row["number"] in {person_number(s.member) for s in songs[:2]}
    assert team_row["photos"] == 1


def test_after_the_scan_everybody_chooses_the_participant(event, songs, fan) -> None:  # noqa: ANN001
    make_songs(event, "Hoops", template_type="WIN_DRAW_LOSS")
    add(fan, songs[0], 80)
    visitor = APIClient()
    rows = choices(visitor)
    assert {(r["number"], r["photos"]) for r in rows} == {
        (person_number(s.member), int(s == songs[0])) for s in songs
    }
    text = str(rows)
    assert not [s for s in (*SECRETS, "Fan One") if s in text]
    songs[0].status = "WITHDRAWN"
    songs[0].save()
    assert len(choices(visitor)) == 2
    m.Festival.objects.filter(pk=event.pk).update(is_published=False)
    assert visitor.get(f"{FAIR}photos/choices/").status_code == 404


def test_photos_and_the_old_link_live_on_when_two_cards_are_joined(songs, fan) -> None:  # noqa: ANN001
    guest = songs[0].member
    old = person_number(guest)
    _, account = _person("singer@example.test", "Singer")
    kept = m.EventRegistration.objects.create(category=songs[0].category, member=account)
    MemberProfile.objects.filter(pk=guest.pk).update(is_guest_profile=True)
    guest.refresh_from_db()
    pk = add(fan, songs[0], 80).json()["id"]
    merge_guest_into_profile(guest, account)
    page = APIClient().get(f"{FAIR}people/{old}/photos/").json()
    account.refresh_from_db()
    assert page["number"] == person_number(account)
    assert [p["id"] for e in page["entries"] for p in e["photos"]] == [pk]
    assert m.EventRegistration.objects.filter(pk=kept.pk).exists()


def test_a_programme_with_one_common_list_has_no_group_name(event, songs) -> None:  # noqa: ANN001
    boss, game = make_admin(event)[0], songs[0].category.module
    empty = m.EventCategory.objects.create(module=game, name="Little ones", format="MANUAL")
    desk = boss.get(f"{FAIR}photos/desk/").json()["programmes"]
    assert [(p["game"], p["group"]) for p in desk] == [("Songs", "")]
    assert {c["group"] for c in choices(APIClient())} == {""}
    assert look(APIClient(), songs[0])["entries"][0]["group"] == ""
    songs[2].category = empty
    songs[2].save()
    assert {c["group"] for c in choices(APIClient())} == {"Songs solo", "Little ones"}
    assert len(boss.get(f"{FAIR}photos/desk/").json()["programmes"]) == 2


def test_photos_of_a_hidden_event_are_hidden(event, songs, fan) -> None:  # noqa: ANN001
    pk = add(fan, songs[0], 80).json()["id"]
    m.Festival.objects.filter(pk=event.pk).update(is_published=False)
    for path in (one(pk), f"{FAIR}people/{person_number(songs[0].member)}/photos/"):
        assert APIClient().get(path).status_code == 404
    assert add(fan, songs[0], 80).status_code == 404
    assert make_admin(event)[0].get(one(pk)).status_code == 200


def test_files_go_when_the_event_is_emptied(  # noqa: ANN201
    event,  # noqa: ANN001
    songs,  # noqa: ANN001
    fan,  # noqa: ANN001
    tmp_path,  # noqa: ANN001
    django_capture_on_commit_callbacks,  # noqa: ANN001
):
    add(fan, songs[0], 80)
    assert len(files(tmp_path)) == 2
    with django_capture_on_commit_callbacks(execute=True):
        clean_up.empty_event(event)
    assert not m.EntryPhoto.objects.exists()
    assert not files(tmp_path)
    assert MemberProfile.objects.filter(full_name="Fan One").exists()


def test_an_event_admin_decides_and_a_journalist_does_not(event, songs, fan) -> None:  # noqa: ANN001
    from accounts.services.roles import assign_role

    client, card = _person("press@example.test", "Press")
    assign_role(card, RoleAssignment.Role.JOURNALIST, scope_festival_id=event.pk)
    assert client.get(f"{FAIR}photos/desk/").status_code == 403
    client, card = _person("helper@example.test", "Helper")
    assign_role(card, RoleAssignment.Role.EVENT_ADMIN, scope_festival_id=event.pk)
    assert client.get(f"{FAIR}photos/desk/").status_code == 200


@pytest.mark.django_db(transaction=True)
def test_many_photos_in_the_same_moment_keep_the_limit(monkeypatch, tmp_path) -> None:  # noqa: ANN001
    monkeypatch.setattr(entry_photos, "MAX_OF_PERSON", 2)
    _, (entry, *_) = make_songs(make_event(0))
    client = _person("fan@example.test", "Fan One")[0]
    codes: list[int] = []
    gate = threading.Barrier(4)

    def send() -> None:
        try:
            gate.wait()
            mine = APIClient()
            mine.force_authenticate(user=client.handler._force_user)
            codes.append(add(mine, entry, 80).status_code)
        finally:
            connections.close_all()

    threads = [threading.Thread(target=send) for _ in range(4)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert sorted(codes) == [201, 201, 409, 409]
    assert len(files(tmp_path)) == 4
