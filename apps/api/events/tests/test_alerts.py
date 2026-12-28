"""Spec 019 Part C: follows and phone alerts (the push sender is mocked; nothing is sent)."""

from __future__ import annotations

import json
from datetime import timedelta
from unittest import mock

import pytest
from django.core.cache import cache
from django.test import override_settings
from django.utils import timezone

from events.models import EventNotice, Follow, Match, PushSent, PushSubscription
from events.services import push
from events.tests.test_live_hub import _event_with_matches
from events.tests.test_site_layout import _client, _member


def _subscribe(slug: str, endpoint: str, follows=(), language="en", user=None, key="key"):  # noqa: ANN001, ANN202
    return _client(user).post(
        "/api/v1/push/subscribe/",
        {
            "festival": slug,
            "endpoint": endpoint,
            "keys": {"p256dh": key, "auth": "secret"},
            "language": language,
            "follows": [str(f) for f in follows],
        },
        format="json",
    )


def _sent_to(sender: mock.MagicMock) -> list[tuple[str, dict]]:
    return [
        (c.kwargs["subscription_info"]["endpoint"], json.loads(c.kwargs["data"]))
        for c in sender.call_args_list
    ]


@pytest.mark.django_db
def test_key_and_subscribe_and_unsubscribe():
    _, fest, _, m = _event_with_matches()
    assert _client().get("/api/v1/push/key/").data == {
        "enabled": True,
        "public_key": "test-public-key",
    }
    reg = m["live"].side_a_registration_id
    assert _subscribe(fest.slug, "https://push.test/a", follows=[reg, "0" * 32]).status_code == 200
    sub = PushSubscription.objects.get()
    assert sub.follows == [str(reg)]  # ids from other events or unknown ones are dropped
    # Subscribing again updates the same row.
    _subscribe(fest.slug, "https://push.test/a", follows=[], language="hi")
    sub.refresh_from_db()
    assert (PushSubscription.objects.count(), sub.language, sub.follows) == (1, "hi", [])
    res = _client().post(
        "/api/v1/push/unsubscribe/",
        {"festival": fest.slug, "endpoint": "https://push.test/a"},
        format="json",
    )
    assert res.status_code == 200
    assert not PushSubscription.objects.exists()
    with override_settings(WEBPUSH_VAPID_PRIVATE_KEY=""):
        assert _client().get("/api/v1/push/key/").data["enabled"] is False
        assert _subscribe(fest.slug, "https://push.test/a").status_code == 503


@pytest.mark.parametrize(
    "address",
    [
        "https://fcm.googleapis.com/fcm/send/abc:APA91b-_x",
        "https://updates.push.services.mozilla.com/wpush/v2/gAAAAA",
        "https://wns2-par02p.notify.windows.com/w/?token=BQYAAA%3d%3d",
        "https://web.push.apple.com/QGuQyavXutnMH",
        "https://FCM.googleapis.com:443/wp/x",
    ],
)
def test_the_services_of_the_browsers_get_the_alerts(address: str) -> None:
    assert push.is_push_service(address)


ELSEWHERE = [
    "http://fcm.googleapis.com/x",
    "https://fcm.googleapis.com:8443/x",
    "https://fcm.googleapis.com.example.org/x",
    "https://example.org/fcm.googleapis.com/x",
    "https://example.org/?https://web.push.apple.com/",
    "https://examplepush.apple.com/x",
    "https://fcm.googleapis.com@example.org/x",
    "https://me@fcm.googleapis.com/x",
    "https://example.org\\.push.apple.com/x",
    "https://example.org#.push.apple.com/x",
    "https://example.org\t.push.apple.com/x",
    "https://web.push.apple.com/x\r\nHost: example.org",
    "https://web.push.apple.com/x\n",
    "https://127.0.0.1/x",
    "https://[::1]/x",
    "https://localhost/x",
    "https:///x",
    "",
]


@pytest.mark.parametrize("address", ELSEWHERE)
def test_nothing_else_gets_a_message_from_this_server(address: str) -> None:
    assert not push.is_push_service(address)


@pytest.mark.django_db
def test_an_address_elsewhere_is_not_kept_and_older_ones_leave(
    django_capture_on_commit_callbacks,  # noqa: ANN001
):
    _, fest, _, m = _event_with_matches()
    for address in ("https://example.org/x", "http://push.test/x", "https://push.test:22/x"):
        assert _subscribe(fest.slug, address).status_code == 400
    assert not PushSubscription.objects.exists()
    match = m["later"]
    follows = [str(match.side_a_registration_id)]
    for address in ("https://example.org/x", "https://push.test/fan"):
        PushSubscription.objects.create(
            festival=fest, endpoint=address, p256dh="key", auth="secret", follows=follows
        )
    with (
        mock.patch("pywebpush.webpush") as sender,
        django_capture_on_commit_callbacks(execute=True),
    ):
        match.status = Match.Status.IN_PROGRESS
        match.save()
    assert [address for address, _ in _sent_to(sender)] == ["https://push.test/fan"]
    assert PushSubscription.objects.get().endpoint == "https://push.test/fan"


@pytest.mark.django_db
def test_a_phone_belongs_to_whoever_is_signed_in_on_it():
    """What is meant for one person must not ring in the hands of the next one."""
    _, fest, _, m = _event_with_matches()
    fan_user, fan = _member("fan@samaj.test", "Fan")
    next_user, next_one = _member("next@samaj.test", "Next")
    reg = m["live"].side_a_registration_id
    for phone in ("https://push.test/family", "https://push.test/own"):
        assert _subscribe(fest.slug, phone, follows=[reg], user=fan_user).status_code == 200

    def whose(phone: str = "family"):  # noqa: ANN202
        return PushSubscription.objects.get(endpoint=f"https://push.test/{phone}").member

    # Knowing the address is not enough to take the phone over.
    assert _subscribe(fest.slug, "https://push.test/family", key="wrong").status_code == 403
    assert (whose(), PushSubscription.objects.filter(p256dh="key").count()) == (fan, 2)

    # Signing out frees this phone, and only this one. What it follows stays, as for a visitor.
    leave = {"endpoint": "https://push.test/family"}
    url = "/api/v1/auth/logout/"
    assert _client(next_user).post(url, leave, format="json").status_code == 200
    assert whose() == fan  # Somebody else's phone is not theirs to free.
    assert _client(fan_user).post(url, leave, format="json").status_code == 200
    assert (whose(), whose("own")) == (None, fan)
    assert PushSubscription.objects.filter(follows=[str(reg)]).count() == 2

    # The next person signs in, and later the session ends by itself.
    _subscribe(fest.slug, "https://push.test/family", user=next_user)
    assert whose() == next_one
    _subscribe(fest.slug, "https://push.test/family")
    assert whose() is None


@pytest.mark.django_db
def test_signing_out_always_works():
    user, _ = _member("fan@samaj.test", "Fan")
    for address in ("", None, "x" * 5000, 7, ["x"]):
        for who in (user, None):
            res = _client(who).post("/api/v1/auth/logout/", {"endpoint": address}, format="json")
            assert res.status_code == 200, address
    assert _client(user).post("/api/v1/auth/logout/").status_code == 200


@pytest.mark.django_db
def test_followed_match_alerts_once_each_for_live_and_result(django_capture_on_commit_callbacks):
    _, fest, _, m = _event_with_matches()
    match = m["later"]  # players 4 and 5, scheduled
    _subscribe(fest.slug, "https://push.test/fan", follows=[match.side_a_registration_id])
    _subscribe(
        fest.slug, "https://push.test/hindi", follows=[match.side_b_registration_id], language="hi"
    )
    _subscribe(fest.slug, "https://push.test/other", follows=[m["live"].side_a_registration_id])
    with mock.patch("pywebpush.webpush") as sender:
        with django_capture_on_commit_callbacks(execute=True):
            match.status = Match.Status.IN_PROGRESS
            match.save()
        with django_capture_on_commit_callbacks(execute=True):
            match.save()  # saving again in the same state sends nothing
        with django_capture_on_commit_callbacks(execute=True):
            match.status = Match.Status.COMPLETED
            match.winner_side = "A"
            match.save()
    sent = _sent_to(sender)
    assert sorted(e for e, _ in sent) == sorted(
        ["https://push.test/fan", "https://push.test/hindi"] * 2
    )
    fan = [p for e, p in sent if e.endswith("/fan")]
    assert fan[0]["title"] == "Playing now: Player 4 vs Player 5"
    assert fan[0]["url"] == f"/events/{fest.slug}"
    assert fan[1]["title"] == "Result: Player 4 vs Player 5"
    assert fan[1]["body"].startswith("Player 4 won")
    hindi = [p for e, p in sent if e.endswith("/hindi")]
    assert hindi[0]["title"].startswith("अभी खेल रहे हैं")
    assert hindi[0]["body"].startswith("पारी कप")
    assert hindi[0]["url"] == f"/hi/events/{fest.slug}"
    assert PushSent.objects.count() == 4


@pytest.mark.django_db
def test_members_own_entries_and_saved_follows_count(django_capture_on_commit_callbacks):
    _, fest, _, m = _event_with_matches()
    match = m["later"]
    player_user = match.side_a_registration.member.user
    fan_user, fan = _member("fan@samaj.test", "Fan")
    # A player gets alerts for their own match without following anyone.
    _subscribe(fest.slug, "https://push.test/player", user=player_user)
    # A signed-in fan follows through the follows endpoint and the device list is merged.
    res = _client(fan_user).post(
        f"/api/v1/festivals/{fest.slug}/follows/",
        {"add": [str(match.side_b_registration_id)]},
        format="json",
    )
    assert res.status_code == 200
    assert res.data["followed"] == [str(match.side_b_registration_id)]
    assert [i["id"] for i in res.data["items"]] == [str(match.id)]
    _subscribe(fest.slug, "https://push.test/fan", user=fan_user)
    with (
        mock.patch("pywebpush.webpush") as sender,
        django_capture_on_commit_callbacks(execute=True),
    ):
        match.status = Match.Status.IN_PROGRESS
        match.save()
    assert sorted(e for e, _ in _sent_to(sender)) == [
        "https://push.test/fan",
        "https://push.test/player",
    ]
    # Own entries show in My event; anonymous follows come from the device list.
    own = _client(player_user).get(f"/api/v1/festivals/{fest.slug}/follows/").data
    assert own["own"] == [str(match.side_a_registration_id)]
    anon = (
        _client()
        .get(f"/api/v1/festivals/{fest.slug}/follows/?ids={m['live'].side_a_registration_id},bad")
        .data
    )
    assert anon["signed_in"] is False
    assert anon["followed"] == [str(m["live"].side_a_registration_id)]
    assert str(m["live"].id) in [i["id"] for i in anon["items"]]
    # Signed-out visitors cannot save follows; removing works.
    assert (
        _client().post(f"/api/v1/festivals/{fest.slug}/follows/", {}, format="json").status_code
        == 403
    )
    _client(fan_user).post(
        f"/api/v1/festivals/{fest.slug}/follows/",
        {"remove": [str(match.side_b_registration_id)]},
        format="json",
    )
    assert not Follow.objects.filter(member=fan).exists()


@pytest.mark.django_db
def test_important_notice_alerts_every_subscriber_once(django_capture_on_commit_callbacks):
    admin_user, fest, _, _ = _event_with_matches()
    _subscribe(fest.slug, "https://push.test/1")
    _subscribe(fest.slug, "https://push.test/2", language="hi")
    url = f"/api/v1/festivals/{fest.slug}/notices/"
    with mock.patch("pywebpush.webpush") as sender:
        with django_capture_on_commit_callbacks(execute=True):
            _client(admin_user).post(url, {"text": "Tea break"}, format="json")  # not important
        assert sender.call_count == 0
        with django_capture_on_commit_callbacks(execute=True):
            res = _client(admin_user).post(
                url,
                {"text": "Hall changed", "text_hi": "हॉल बदला", "important": True},
                format="json",
            )
        with django_capture_on_commit_callbacks(execute=True):
            _client(admin_user).patch(
                f"/api/v1/notices/{res.data['id']}/", {"text": "Hall changed to B"}, format="json"
            )
    sent = dict(_sent_to(sender))
    assert len(sender.call_args_list) == 2  # the edit does not alert again
    assert sent["https://push.test/1"]["body"] == "Hall changed"
    assert sent["https://push.test/2"]["body"] == "हॉल बदला"
    assert sent["https://push.test/1"]["title"].startswith("Important notice")
    assert EventNotice.objects.filter(important=True).count() == 1


@pytest.mark.django_db
def test_no_alert_comes_from_the_clock(django_capture_on_commit_callbacks):
    _, fest, _, m = _event_with_matches()
    match = m["later"]
    match.scheduled_at = timezone.now() + timedelta(minutes=8)
    match.save()
    _subscribe(fest.slug, "https://push.test/ok", follows=[match.side_a_registration_id])
    cache.clear()
    with mock.patch("pywebpush.webpush") as sender:
        with django_capture_on_commit_callbacks(execute=True):
            _client().get(f"/api/v1/festivals/{fest.slug}/live/")
    assert sender.call_count == 0


@pytest.mark.django_db
def test_an_announced_match_rings_and_expired_subscriptions_are_removed(
    django_capture_on_commit_callbacks,
):
    from pywebpush import WebPushException

    _, fest, _, m = _event_with_matches()
    match = m["later"]
    match.soon_at = timezone.now() + timedelta(minutes=15)
    match.save()
    reg = match.side_a_registration_id
    _subscribe(fest.slug, "https://push.test/ok", follows=[reg])
    _subscribe(fest.slug, "https://push.test/gone", follows=[reg])
    cache.clear()
    gone = WebPushException("gone", response=mock.Mock(status_code=410))

    def send(**kwargs):  # noqa: ANN003, ANN202
        if kwargs["subscription_info"]["endpoint"].endswith("/gone"):
            raise gone

    with mock.patch("pywebpush.webpush", side_effect=send) as sender:
        for _ in range(2):  # Once for each time that was announced.
            with django_capture_on_commit_callbacks(execute=True):
                push.notify_soon(match.pk, match.soon_at)
    assert sender.call_count == 2
    ok = [
        c
        for c in sender.call_args_list
        if c.kwargs["subscription_info"]["endpoint"].endswith("/ok")
    ]
    title = json.loads(ok[0].kwargs["data"])["title"]
    assert title.startswith("Starts soon, about ") and title.endswith(": Player 4 vs Player 5")
    assert list(PushSubscription.objects.values_list("endpoint", flat=True)) == [
        "https://push.test/ok"
    ]
