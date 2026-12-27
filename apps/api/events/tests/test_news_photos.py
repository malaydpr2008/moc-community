"""Spec 080: up to five photos of a story. A wrong one is changed, and then it is really gone."""

from __future__ import annotations

import io
import uuid
from typing import Any

import pytest
from PIL import Image
from rest_framework.test import APIClient

from accounts.tests.test_member_register import _person
from events import models as m
from events.services import clean_up, news_photos
from events.tests.test_news import (  # noqa: F401
    _apart,
    _boss,
    _decide,
    _files,
    _photo,
    _send,
    _writer,
    env,
)

pytestmark = pytest.mark.django_db


@pytest.fixture
def boss() -> APIClient:
    return _boss()


@pytest.fixture
def post(env, boss) -> m.NewsPost:  # noqa: ANN001, F811
    """Posted by an admin, with one photo."""
    assert _send(boss, env["final"], heading="A story", photo=_photo(60)).status_code == 201
    return m.NewsPost.objects.get()


@pytest.fixture
def then(django_capture_on_commit_callbacks):  # noqa: ANN001, ANN201
    """As in real life: files go once the change is saved."""
    return lambda: django_capture_on_commit_callbacks(execute=True)


def path(post: m.NewsPost, photo: Any = "") -> str:
    return f"/api/v1/news/{post.pk}/photos/{f'{photo}/' if photo else ''}"


def more(client: APIClient, post: m.NewsPost, side: int = 60, **words: Any) -> Any:
    body = {"id": str(uuid.uuid4()), "photo": _photo(side), **words}
    return client.post(path(post), body, format="multipart")


def first(client: APIClient, post: m.NewsPost, side: int = 90, **words: Any) -> Any:
    post.refresh_from_db()
    body = {"version": post.version, "photo": _photo(side), **words}
    return client.post(f"/api/v1/news/{post.pk}/photo/", body, format="multipart")


def width(res: Any) -> int:
    assert res.status_code == 200, res.status_code
    return Image.open(io.BytesIO(b"".join(res.streaming_content))).width


def test_a_wrong_photo_is_changed_and_gone(post, boss, then) -> None:  # noqa: ANN001
    visitor = APIClient()
    m.NewsPost.objects.update(caption="Wrong name")
    old, address = _files(), f"/api/v1/news/{post.pk}/photo/"
    before = visitor.get(address)
    assert width(before) == 60
    key = visitor.get(f"/api/v1/news/{post.pk}/").json()["photo_key"]
    with then():
        res = first(boss, post, caption_hi="सही")
    assert res.status_code == 200, res.content
    assert (res.json()["caption"], res.json()["caption_hi"]) == ("", "सही")
    assert res.json()["photo_key"] != key
    assert len(_files()) == 2 and not set(_files()) & set(old)
    # A browser that has the old one gets the new one, not "nothing new".
    again = visitor.get(address, HTTP_IF_NONE_MATCH=before["ETag"])
    assert width(again) == 90
    small = visitor.get(f"{address}?size=small")
    assert small["ETag"] != again["ETag"]


def test_a_change_that_fails_leaves_everything_as_it_was(post, boss, then) -> None:  # noqa: ANN001
    old = _files()
    with then():
        stale = boss.post(
            f"/api/v1/news/{post.pk}/photo/",
            {"version": 77, "photo": _photo(90)},
            format="multipart",
        )
        assert stale.json()["code"] == "changed"
        assert first(boss, post, photo=None or "").json()["code"] in (
            "photo_missing",
            "invalid_image",
        )
    assert _files() == old
    assert width(boss.get(f"/api/v1/news/{post.pk}/photo/")) == 60


def test_up_to_five_photos_with_words(post, boss, then) -> None:  # noqa: ANN001
    visitor = APIClient()
    same = str(uuid.uuid4())
    for _ in range(2):  # Sent twice: there once.
        assert more(boss, post, id=same, caption="The team").status_code == 200
    for n in range(3):
        assert more(boss, post, 70 + n).status_code == 200
    full = more(boss, post)
    assert (full.status_code, full.json()["code"]) == (409, "photos_full")
    assert len(_files()) == 10
    story = visitor.get(f"/api/v1/news/{post.pk}/").json()
    assert [p["caption"] for p in story["photos"]] == ["The team", "", "", ""]
    assert (story["photo_count"], story["photos"][1]["ratio"]) == (5, 200)
    assert visitor.get("/api/v1/festivals/fair/news/").json()["posts"][0]["photo_count"] == 5
    assert width(visitor.get(path(post, story["photos"][2]["id"]))) == 71

    words = {"caption_hi": "टीम"}
    assert boss.patch(path(post, same), words, format="json").status_code == 200
    with then():
        assert boss.delete(path(post, story["photos"][3]["id"])).status_code == 200
    assert len(_files()) == 8
    story = visitor.get(f"/api/v1/news/{post.pk}/").json()
    assert story["photos"][0]["caption_hi"] == "टीम" and len(story["photos"]) == 3
    # An id belongs to one story.
    assert _send(boss, None, kind="NOTICE", line=None, heading="Other").status_code == 201
    other = m.NewsPost.objects.get(heading="Other")
    assert more(boss, other, id=same).json()["code"] == "already_used"
    assert boss.delete(path(other, same)).status_code == 404


def test_the_next_photo_moves_up(post, boss, then) -> None:  # noqa: ANN001
    more(boss, post, 70, caption="Second")

    def remove() -> Any:
        post.refresh_from_db()
        with then():
            return boss.delete(f"/api/v1/news/{post.pk}/photo/?version={post.version}")

    row = remove().json()
    assert (row["caption"], row["photo_count"], row["photos"]) == ("Second", 1, [])
    assert len(_files()) == 2 and width(APIClient().get(f"/api/v1/news/{post.pk}/photo/")) == 70
    # The story has words, so it stays without a photo.
    assert remove().json()["photo"] == "NONE" and _files() == []
    assert remove().json()["code"] == "changed"
    assert first(boss, post).json()["photo"] == "EVERYONE"
    m.NewsPost.objects.update(heading="", site_words=[])
    assert remove().json()["code"] == "words_missing"
    assert len(_files()) == 2
    assert boss.delete(f"/api/v1/news/{post.pk}/photo/").json()["code"] == "changed"


def test_who_sees_and_who_changes_the_other_photos(env, boss) -> None:  # noqa: ANN001, F811
    mine, visitor = _writer(env["fair"]), APIClient()
    other = _writer(env["fair"], "other@example.test")
    member, _ = _person("member@example.test", "Member")
    _send(mine, env["final"], heading="A story", photo=_photo(60))
    post = m.NewsPost.objects.get()
    assert more(mine, post).status_code == 200
    photo = m.NewsPhoto.objects.get()

    def seen() -> list[int]:
        return [
            c.get(path(post, photo.pk)).status_code for c in (visitor, member, other, mine, boss)
        ]

    assert seen() == [404, 404, 404, 200, 200]  # It waits.
    for client in (visitor, member, other):
        assert more(client, post).status_code in (401, 403)
        assert first(client, post).status_code in (401, 403)
        assert client.delete(path(post, photo.pk)).status_code in (401, 403)
        assert client.patch(path(post, photo.pk), {}, format="json").status_code in (401, 403)
    _decide(boss, post, "POST")
    assert seen() == [200] * 5
    assert more(mine, post).status_code == 403  # Now readers see it: an admin looks first.
    m.NewsPost.objects.update(photo_public=False)
    assert seen() == [404, 200, 200, 200, 200]
    assert "no-store" in member.get(path(post, photo.pk))["Cache-Control"]
    _decide(boss, post, "HIDE")
    assert seen() == [404, 404, 404, 404, 200]
    # Hidden news tells a visitor nothing, also not that it is there.
    assert visitor.get(path(post, uuid.uuid4())).status_code == 404


def test_the_other_photos_are_clean_and_named_by_nobody(post, boss) -> None:  # noqa: ANN001
    more(boss, post, 1200)
    photo = m.NewsPhoto.objects.get()
    assert photo.photo.name.startswith(f"private/news/{post.festival_id}/")
    data = b"".join(boss.get(path(post, photo.pk)).streaming_content)
    assert b"SECRET" not in data and Image.open(io.BytesIO(data)).width == 1200
    assert width(boss.get(f"{path(post, photo.pk)}?size=small")) == 640


def test_all_photos_go_with_the_story(env, boss, then) -> None:  # noqa: ANN001, F811
    mine = _writer(env["fair"])
    _send(mine, env["final"], heading="One")
    waits = m.NewsPost.objects.get()
    more(mine, waits)
    with then():
        assert _decide(boss, waits, "REFUSE").status_code == 200
    assert _files() == [] and not m.NewsPhoto.objects.exists()
    _send(boss, env["final"], heading="Two")
    more(boss, m.NewsPost.objects.get(heading="Two"))
    assert len(_files()) == 4
    preview = clean_up.preview_event(env["fair"])
    with then():
        clean_up.delete_event(env["fair"], actor=None, confirm="Fair", seen=preview["seen"])
    assert _files() == [] and not m.NewsPost.objects.exists()


def test_a_photo_that_cannot_be_saved_leaves_no_file(post, boss, monkeypatch) -> None:  # noqa: ANN001
    old = _files()

    def fails(*_: Any, **__: Any) -> None:
        raise RuntimeError("no room")

    monkeypatch.setattr(news_photos.news, "corrected", fails)
    boss.raise_request_exception = False
    assert more(boss, post).status_code == 500
    assert first(boss, post).status_code == 500
    assert _files() == old and not m.NewsPhoto.objects.exists()
