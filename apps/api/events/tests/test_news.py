"""Spec 013 story 7: news from ready lines. Made-up people only."""

from __future__ import annotations

import io
import json
import uuid
from pathlib import Path
from typing import Any
from unittest import mock

import pytest
from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from PIL import Image
from rest_framework.test import APIClient

from accounts.models import MemberProfile, RoleAssignment
from accounts.services.roles import assign_role
from accounts.tests.test_member_register import _person
from core.models import HistoryEntry
from events import models as m
from events.services import clean_up, news
from events.tests.test_volunteers import _phone, _sent

pytestmark = pytest.mark.django_db
Role = RoleAssignment.Role
URL = "/api/v1/festivals/fair/news/"


@pytest.fixture(autouse=True)
def _apart(settings, tmp_path):  # noqa: ANN001, ANN202
    settings.MEDIA_ROOT = tmp_path
    cache.clear()
    yield
    cache.clear()


@pytest.fixture
def env() -> dict[str, Any]:
    fair = m.Festival.objects.create(title="Fair", slug="fair", is_published=True)
    game = m.ActivityModule.objects.create(festival=fair, name="Hoops", name_hi="छल्ला")
    group = m.EventCategory.objects.create(module=game, name="Open", format="KNOCKOUT")
    people = []
    for name, hindi, village in (("Asha", "आशा", "Rampura"), ("Bela", "", "Sagarpur")):
        _, card = _person(f"{name.lower()}@example.test", name)
        card.full_name_hi, card.village_unit = hindi, village
        card.phone, card.father_or_spouse_name = "+919876500011", "Secret Father"
        card.save()
        people.append(m.EventRegistration.objects.create(category=group, member=card))
    final = m.Match.objects.create(
        category=group,
        round_label="Final",
        side_a_registration=people[0],
        side_b_registration=people[1],
        winner_registration=people[1],
        winner_side="B",
        status="COMPLETED",
        score_payload={"sets": [{"a": 15, "b": 21}, {"a": 21, "b": 18}, {"a": 17, "b": 21}]},
    )
    return {"fair": fair, "game": game, "group": group, "people": people, "final": final}


def _boss() -> APIClient:
    return _person("boss@example.test", "Boss", Role.ADMIN)[0]


def _writer(fair: m.Festival, email: str = "writer@example.test") -> APIClient:
    client, card = _person(email, "Writer")
    assign_role(card, Role.JOURNALIST, scope_festival_id=fair.pk)
    return client


def _photo(side: int = 1200) -> SimpleUploadedFile:
    out = io.BytesIO()
    exif = Image.Exif()
    exif[0x010E] = "SECRET PLACE"
    Image.new("RGB", (side, side // 2), "red").save(out, format="JPEG", exif=exif)
    return SimpleUploadedFile("a.jpg", out.getvalue(), content_type="image/jpeg")


def _line(text: str) -> str:
    return str(m.PunchLine.objects.get(text__contains=text).pk)


def _send(client: APIClient, match: m.Match | None = None, **more: Any) -> Any:
    body = {"id": str(uuid.uuid4()), "kind": "WINNER", "line": _line("What a match"), **more}
    if match is not None:
        body |= {"subject_type": "match", "subject_id": str(match.pk)}
    if "photo" not in body:
        body["photo"] = _photo()
    return client.post(URL, {k: v for k, v in body.items() if v is not None}, format="multipart")


def _decide(client: APIClient, post: m.NewsPost, decision: str) -> Any:
    post.refresh_from_db()
    body = {"decision": decision, "version": post.version}
    return client.post(f"/api/v1/news/{post.pk}/decide/", body, format="json")


def _files() -> list[str]:
    from django.conf import settings

    return [str(p) for p in Path(settings.MEDIA_ROOT).rglob("*.jpg")]


def test_two_taps_and_a_photo_make_news_that_waits_until_it_is_posted(env) -> None:  # noqa: ANN001
    writer, boss = _writer(env["fair"]), _boss()
    res = _send(writer, env["final"])
    assert res.status_code == 201, res.content
    assert res.json()["line"] == "What a match! Bela wins 21–15, 18–21, 21–17."
    assert res.json()["line_hi"] == "क्या मुकाबला था! Bela की जीत, 21–15, 18–21, 21–17।"
    post = m.NewsPost.objects.get()
    # ADR 0027: for everybody, as soon as it is posted.
    assert (post.state, post.photo_public, post.photo_ratio) == ("WAITING", True, 200)

    visitor = APIClient()
    nothing = {"posts": [], "more": False, "pinned": None, "games": [], "kinds": []}
    assert visitor.get(URL).json() == nothing
    assert visitor.get(f"/api/v1/news/{post.pk}/").status_code == 404
    assert visitor.get("/api/v1/festivals/fair/sections/").json()["news"] is False

    desk = _decide(boss, post, "POST").json()
    assert [p["state"] for p in desk["posts"]] == ["POSTED"]
    assert desk["posts"][0]["author"] == "Writer"
    listed = visitor.get(URL)
    assert [p["id"] for p in listed.json()["posts"]] == [str(post.pk)]
    assert listed["Cache-Control"] == "public, no-cache"
    assert visitor.get("/api/v1/festivals/fair/sections/").json()["news"] is True
    assert HistoryEntry.objects.filter(action="news.post").count() == 1


def test_public_news_has_no_private_details_and_no_writer(env) -> None:  # noqa: ANN001
    assert _send(_boss(), env["final"]).status_code == 201
    post = m.NewsPost.objects.get()
    for path in (URL, f"/api/v1/news/{post.pk}/"):
        text = json.dumps(APIClient().get(path).json())
        for private in ("98765", "Secret Father", "example.test", "Boss", "private/", "author"):
            assert private not in text


def test_who_sees_a_photo(env) -> None:  # noqa: ANN001
    writer, boss, visitor = _writer(env["fair"]), _boss(), APIClient()
    member, _ = _person("member@example.test", "Member")
    other = _writer(env["fair"], "other@example.test")
    _send(writer, env["final"])
    post = m.NewsPost.objects.get()
    path = f"/api/v1/news/{post.pk}/photo/"

    def seen() -> list[int]:
        return [c.get(path).status_code for c in (visitor, member, other, writer, boss)]

    assert seen() == [404, 404, 404, 200, 200]  # waiting
    _decide(boss, post, "POST")
    assert seen() == [200] * 5
    post.refresh_from_db()
    change = {"version": post.version, "photo_public": False}
    assert writer.patch(f"/api/v1/news/{post.pk}/", change, format="json").status_code == 403
    assert boss.patch(f"/api/v1/news/{post.pk}/", change, format="json").status_code == 200
    assert seen() == [404, 200, 200, 200, 200]  # members
    m.NewsPost.objects.update(photo_public=True)
    _decide(boss, post, "HIDE")
    assert seen() == [404, 404, 404, 404, 200]
    _decide(boss, post, "SHOW")
    env["fair"].is_published = False
    env["fair"].save()
    assert visitor.get(path).status_code == 404


def test_photo_is_small_clean_and_never_kept_by_others(env) -> None:  # noqa: ANN001
    boss = _boss()
    _send(boss, env["final"])
    post = m.NewsPost.objects.get()
    assert post.photo.name.startswith("private/news/")
    for public, rule in ((True, "private, max-age=60, must-revalidate"), (False, "no-store")):
        m.NewsPost.objects.update(photo_public=public)
        for query, width in (("", 1200), ("?size=small", 640)):
            path = f"/api/v1/news/{post.pk}/photo/{query}"
            res = boss.get(path)
            assert rule in res["Cache-Control"]
            data = b"".join(res.streaming_content)
            assert b"SECRET" not in data
            assert Image.open(io.BytesIO(data)).width == width
            if public:
                assert boss.get(path, HTTP_IF_NONE_MATCH=res["ETag"]).status_code == 304


def test_whoever_writes_can_keep_the_photo_for_members(env) -> None:  # noqa: ANN001
    assert _send(_writer(env["fair"]), env["final"], photo_public="false").status_code == 201
    assert m.NewsPost.objects.get().photo_public is False


def test_refused_news_loses_its_photo(  # noqa: ANN201
    env,  # noqa: ANN001
    django_capture_on_commit_callbacks,  # noqa: ANN001
):
    _send(_writer(env["fair"]), env["final"])
    post, boss = m.NewsPost.objects.get(), _boss()
    assert len(_files()) == 2
    with django_capture_on_commit_callbacks(execute=True):
        assert _decide(boss, post, "REFUSE").status_code == 200
    assert _files() == []
    post.refresh_from_db()
    assert (post.state, bool(post.photo)) == ("REFUSED", False)
    assert _decide(boss, post, "POST").status_code == 409


def test_who_may_send(env) -> None:  # noqa: ANN001
    fair = env["fair"]
    elsewhere = m.Festival.objects.create(title="Other", slug="other", is_published=True)
    member, _ = _person("member@example.test", "Member")
    helper, card = _person("helper@example.test", "Helper")
    m.VolunteerRequest.objects.create(
        festival=fair,
        member=card,
        tasks=["MEDIA"],
        approved_tasks=["MEDIA"],
        status="APPROVED",
        asked_at=env["final"].created_at,
    )
    for client in (APIClient(), member, helper, _writer(elsewhere)):
        assert _send(client, env["final"]).status_code in (401, 403)
        for page in ("write", "desk"):
            assert client.get(f"{URL}{page}/").status_code in (401, 403)
    assert not m.NewsPost.objects.exists()
    scorer, card = _person("scorer@example.test", "Scorer")
    assign_role(card, Role.JOURNALIST)
    assert _send(scorer, env["final"]).status_code == 201
    post = m.NewsPost.objects.get()
    assert _decide(scorer, post, "POST").status_code == 403


def test_a_journalist_of_one_event_gets_no_other_rights(env) -> None:  # noqa: ANN001
    writer = _writer(env["fair"])
    notice = {"text": "Hello", "text_hi": ""}
    res = writer.post("/api/v1/festivals/fair/notices/", notice, format="json")
    assert res.status_code == 403
    assert writer.get("/api/v1/news-lines/").status_code == 403
    assert writer.get("/api/v1/festivals/fair/volunteers/").status_code == 403
    # The Workspace knows their event, and gives them no match to score.
    work = writer.get("/api/v1/work/assignments/").json()
    assert [f["slug"] for f in work["festivals"]] == ["fair"]
    assert work["matches"] == []


def test_writers_see_only_their_own_news(env) -> None:  # noqa: ANN001
    writer, other = _writer(env["fair"]), _writer(env["fair"], "other@example.test")
    _send(writer, env["final"])
    assert len(writer.get(f"{URL}desk/").json()["posts"]) == 1
    assert other.get(f"{URL}desk/").json()["posts"] == []


def test_the_page_offers_the_champion_only_for_the_final(env) -> None:  # noqa: ANN001
    final, group = env["final"], env["group"]
    final.round_number = 2
    final.save()
    semi = m.Match.objects.create(
        category=group,
        round_number=1,
        next_match=final,
        side_a_registration=env["people"][1],
        side_b_label="Guest",
        winner_registration=env["people"][1],
        winner_side="A",
        status="COMPLETED",
    )
    writer = _writer(env["fair"])
    data = writer.get(f"{URL}write/").json()
    assert data["can_post"] is False
    about = {s["id"]: s for s in data["subjects"]}
    places = {k: {v["place"]: v["text"] for v in s["values"]} for k, s in about.items()}
    assert places[str(final.pk)]["champion"] == "Bela"
    assert places[str(final.pk)]["village"] == "Sagarpur"
    assert "champion" not in places[str(semi.pk)] and "score" not in places[str(semi.pk)]
    assert "98765" not in json.dumps(data) and "Secret Father" not in json.dumps(data)
    # Nobody wants to read that a match did not take place, unless it was the final.
    m.Match.objects.update(status="WALKOVER")
    offered = {s["id"] for s in writer.get(f"{URL}write/").json()["subjects"]}
    assert str(final.pk) in offered and str(semi.pk) not in offered


def test_a_line_needs_its_result(env) -> None:  # noqa: ANN001
    final = env["final"]
    final.status, final.winner_registration, final.winner_side = "IN_PROGRESS", None, ""
    final.save()
    res = _send(_boss(), final)
    assert (res.status_code, res.json()["code"]) == (409, "result_missing")
    assert _files() == [] and not m.NewsPost.objects.exists()


def test_waiting_words_follow_the_result_and_posted_ones_stay(env) -> None:  # noqa: ANN001
    final, boss = env["final"], _boss()
    _send(_writer(env["fair"]), final)
    post = m.NewsPost.objects.get()
    final.winner_registration, final.winner_side = env["people"][0], "A"
    final.score_payload = {"sets": [{"a": 21, "b": 9}]}
    final.save()
    _decide(boss, post, "POST")
    post.refresh_from_db()
    assert post.line == "What a match! Asha wins 21–9."
    assert "आशा" in post.line_hi
    final.score_payload = {"sets": [{"a": 21, "b": 1}]}
    final.save()
    m.PunchLine.objects.filter(pk=_line("What a match")).update(text="Changed")
    assert APIClient().get(URL).json()["posts"][0]["line"] == "What a match! Asha wins 21–9."


def test_news_whose_result_was_taken_back_cannot_be_posted(env) -> None:  # noqa: ANN001
    boss, final = _boss(), env["final"]
    _send(_writer(env["fair"]), final)
    final.status, final.winner_registration = "SCHEDULED", None
    final.save()
    post = m.NewsPost.objects.get()
    assert boss.get(f"{URL}desk/").json()["posts"][0]["ready"] is False
    assert _decide(boss, post, "POST").json()["code"] == "result_missing"


def test_sending_twice_makes_one_post(env) -> None:  # noqa: ANN001
    writer, same = _writer(env["fair"]), str(uuid.uuid4())
    assert _send(writer, env["final"], id=same).status_code == 201
    assert _send(writer, env["final"], id=same).status_code == 200
    assert m.NewsPost.objects.count() == 1 and len(_files()) == 2
    assert _send(_boss(), env["final"], id=same).status_code == 409


def test_what_is_missing_is_said(env) -> None:  # noqa: ANN001
    boss = _boss()
    assert _send(boss, env["final"], photo=None).json()["code"] == "photo_missing"
    assert _send(boss).json()["code"] == "subject_missing"
    bad = SimpleUploadedFile("a.jpg", b"not a photo", content_type="image/jpeg")
    assert _send(boss, env["final"], photo=bad).json()["code"] == "invalid_image"
    notice = {"kind": "NOTICE", "line": _line("Please note"), "photo": None}
    assert _send(boss, **notice).json()["code"] == "words_missing"
    res = _send(boss, **notice, heading="Lunch at one", body="In the hall.")
    assert (res.status_code, res.json()["photo"]) == (201, "NONE")
    other = m.Festival.objects.create(title="Other", slug="other", is_published=True)
    env["game"].festival = other
    env["game"].save()
    assert _send(boss, env["final"]).json()["code"] == "subject_missing"


def test_two_organizers_do_not_overwrite_each_other(env) -> None:  # noqa: ANN001
    boss = _boss()
    _send(boss, env["final"], heading="First")
    post = m.NewsPost.objects.get()
    path = f"/api/v1/news/{post.pk}/"
    assert boss.patch(path, {"version": 1, "heading": "Second"}, format="json").status_code == 200
    res = boss.patch(path, {"version": 1, "heading": "Third"}, format="json")
    assert (res.status_code, res.json()["code"]) == (409, "changed")


def test_stage_news(env) -> None:  # noqa: ANN001
    entry = m.PerformanceEntry.objects.create(
        category=env["group"], registration=env["people"][0], status="COMPLETED"
    )
    res = _send(
        _boss(),
        kind="STAGE",
        line=_line("Applause"),
        subject_type="performance",
        subject_id=str(entry.pk),
    )
    assert res.json()["line"] == "Applause for Asha!"
    assert res.json()["line_hi"] == "आशा के लिए तालियाँ!"


def test_the_starter_lines_are_right() -> None:
    lines = list(m.PunchLine.objects.all())
    assert {x.kind for x in lines} == set(m.NewsKind.values)
    for x in lines:
        news.check_line(x.text, x.text_hi)


def test_lines_are_changed_on_the_site() -> None:
    boss = _boss()
    path = "/api/v1/news-lines/"

    def add(text: str, text_hi: str) -> Any:
        body = {"kind": "WINNER", "text": text, "text_hi": text_hi}
        return boss.post(path, body, format="json")

    assert add("Bravo {winner}!", "शाबाश {winner}!").status_code == 201
    assert add("Bravo {winner}!", "").json()["code"] == "both_languages"
    assert add("Bravo {phone}!", "शाबाश {phone}!").json()["code"] == "unknown_place"
    assert add("Bravo {winner!", "शाबाश {winner!").json()["code"] == "unknown_place"
    assert add("Bravo {winner}!", "शाबाश!").json()["code"] == "places_differ"
    line = m.PunchLine.objects.get(text="Bravo {winner}!")
    res = boss.patch(f"{path}{line.pk}/", {"in_use": False}, format="json")
    assert res.json()["in_use"] is False
    member, _ = _person("member@example.test", "Member")
    assert member.post(path, {}, format="json").status_code == 403


def test_list_comes_in_pages_without_a_query_per_row(  # noqa: ANN201
    env,  # noqa: ANN001
    django_assert_max_num_queries,  # noqa: ANN001
):
    from django.utils import timezone

    m.NewsPost.objects.bulk_create(
        m.NewsPost(
            festival=env["fair"],
            kind="WINNER",
            match=env["final"],
            line=str(i),
            line_hi=str(i),
            state="POSTED",
            posted_at=timezone.now(),
        )
        for i in range(25)
    )
    with django_assert_max_num_queries(7):
        first = APIClient().get(URL).json()
    with django_assert_max_num_queries(2):  # Made once for the whole crowd.
        assert APIClient().get(URL).json() == first
    second = APIClient().get(f"{URL}?page=2").json()
    assert (len(first["posts"]), first["more"]) == (20, True)
    assert (len(second["posts"]), second["more"]) == (5, False)
    assert len(APIClient().get(f"{URL}?page=x").json()["posts"]) == 20


def test_deleting_the_event_deletes_the_photos(  # noqa: ANN201
    env,  # noqa: ANN001
    django_capture_on_commit_callbacks,  # noqa: ANN001
):
    _send(_boss(), env["final"])
    assert len(_files()) == 2
    preview = clean_up.preview_event(env["fair"])
    with django_capture_on_commit_callbacks(execute=True):
        clean_up.delete_event(env["fair"], actor=None, confirm="Fair", seen=preview["seen"])
    assert _files() == [] and not m.NewsPost.objects.exists()


def test_list_can_show_one_kind(env) -> None:  # noqa: ANN001
    boss = _boss()
    _send(boss, env["final"])
    _send(boss, kind="NOTICE", line=_line("Good to know"), photo=None, heading="Late")
    kinds = lambda query: [p["kind"] for p in APIClient().get(URL + query).json()["posts"]]  # noqa: E731
    assert kinds("") == kinds("?kind=nonsense") == ["NOTICE", "WINNER"]
    assert kinds("?kind=NOTICE") == ["NOTICE"]
    assert kinds("?kind=WINNER&page=1") == ["WINNER"]


def test_alert_when_news_waits(env, django_capture_on_commit_callbacks) -> None:  # noqa: ANN001
    fair, final = env["fair"], env["final"]
    boss, boss_card = _person("boss@example.test", "Boss", Role.ADMIN)
    _, organizer = _person("site@example.test", "Site", Role.ADMIN)
    _, other = _person("other@example.test", "Other")
    elsewhere = m.Festival.objects.create(title="Other", slug="other", is_published=True)
    assign_role(other, Role.EVENT_ADMIN, scope_festival_id=elsewhere.pk)
    writer = _writer(fair)
    writer_card = MemberProfile.objects.get(full_name="Writer")
    _phone(fair, boss_card, "hi")
    for card in (organizer, other, writer_card):
        _phone(fair, card)
    run = lambda: django_capture_on_commit_callbacks(execute=True)  # noqa: E731
    page = "/work/events/fair/news"
    with mock.patch("pywebpush.webpush") as sender:
        with run():
            _send(writer, final)
        body = [json.loads(c.kwargs["data"])["body"] for c in sender.call_args_list]
        assert sorted(_sent(sender)) == [
            ("Boss", "नया समाचार देखें", f"/hi{page}"),
            ("Site", "News to look at", page),
        ]
        assert "What a match! Bela wins 21–15, 18–21, 21–17." in body
        with run():  # More within 10 minutes: no alert each.
            _send(writer, final)
            _send(writer, final)
        assert _sent(sender) == []
        cache.delete(f"moc_community:news-told:{fair.pk}")  # 10 minutes later
        with run():  # Anyone who opens the live page sets it off.
            assert APIClient().get("/api/v1/festivals/fair/live/").status_code == 200
        assert ("Site", "News to look at: 3", page) in _sent(sender)
        with run():  # An organizer's own news needs nobody's OK.
            cache.delete(f"moc_community:news-told:{fair.pk}")
            _send(boss, final)
        assert _sent(sender) == []
        # Everything was decided before the next alert: nothing is left to say.
        with run():
            news.push.something_new("news", fair)
            m.NewsPost.objects.update(state="POSTED")
            news.tell_waiting(fair)
        assert _sent(sender) == []


def test_first_page_has_the_newest_public_news(env) -> None:  # noqa: ANN001
    boss = _boss()
    _send(_writer(env["fair"]), env["final"])  # Waits, so it is not there.
    for n in range(4):
        _send(boss, kind="NOTICE", line=_line("Good to know"), photo=None, heading=f"N{n}")
    draft = m.Festival.objects.create(title="Draft", slug="draft", is_published=False)
    m.NewsPost.objects.filter(heading="N3").update(festival=draft)
    text = APIClient().get("/api/v1/home/").content.decode()
    assert [p["heading"] for p in json.loads(text)["latest_news"]] == ["N2", "N1", "N0"]
    for secret in ("Writer", "Boss", "Secret Father", "+919876500011"):
        assert secret not in json.dumps(json.loads(text)["latest_news"])


def test_a_trusted_journalist_posts_at_once_and_decides_about_no_other_news(env) -> None:  # noqa: ANN001
    waiting = _writer(env["fair"])
    _send(waiting, env["final"])
    other = m.NewsPost.objects.get()
    client, card = _person("trusted@example.test", "Trusted")
    RoleAssignment.objects.create(member=card, role=Role.TRUSTED_WRITER)
    writing = client.get("/api/v1/festivals/fair/news/write/").json()
    assert (writing["can_post"], writing["at_once"]) == (False, True)
    res = _send(client, env["final"])
    assert res.status_code == 201, res.content
    post = m.NewsPost.objects.exclude(pk=other.pk).get()
    assert (post.state, post.photo_public) == ("POSTED", True)
    assert [p["id"] for p in APIClient().get(URL).json()["posts"]] == [str(post.pk)]
    for decision in ("POST", "REFUSE", "HIDE", "SHOW"):
        assert _decide(client, other, decision).status_code == 403
    desk = client.get("/api/v1/festivals/fair/news/desk/").json()
    assert [p["id"] for p in desk["posts"]] == [str(post.pk)]
    assert client.get("/api/v1/news-lines/").status_code == 403
