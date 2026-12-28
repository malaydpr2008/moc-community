"""Every picture that people bring in is drawn anew: under a name of ours, small, and without what
the phone wrote into it. The name decides what a browser takes a file for."""

from __future__ import annotations

import io
import re
from pathlib import Path
from typing import Any

import pytest
from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from PIL import Image, PngImagePlugin

from accounts.models import RoleAssignment
from accounts.tests.test_member_register import _person
from core.models import SiteSettings
from core.private_images import (
    COVER_SIDE,
    MAX_PIXELS,
    PORTRAIT_SIDE,
    PrivateImageError,
    cover,
    portrait,
    sanitize_private_image,
    small_logo,
)
from events.models import Festival, LastingTeam, TeamGame

SCRIPT = "<script>alert(1)</script>"
OURS = r"[0-9a-f]{32}\.jpg"
OUR_LOGO = r"logo-[0-9a-f]{12}\.(png|jpg)"


@pytest.fixture(autouse=True)
def _apart(settings: Any, tmp_path: Path) -> Any:
    settings.MEDIA_ROOT = tmp_path
    cache.clear()
    yield
    cache.clear()


def _upload(image: Image.Image, kind: str, name: str = "me.jpg", **more: Any) -> Any:
    out = io.BytesIO()
    image.save(out, format=kind, **more)
    return SimpleUploadedFile(name, out.getvalue(), "text/html")


def _photo(name: str = "me.jpg", size: tuple[int, int] = (1200, 900)) -> Any:
    """As a phone takes it: with the place, a note, and more behind the picture."""
    notes = Image.Exif()
    notes[0x0112] = 6  # Taken upright.
    notes[0x010E] = SCRIPT
    notes.get_ifd(0x8825)[1] = "N"
    photo = _upload(Image.new("RGB", size, "red"), "JPEG", name, exif=notes, comment=SCRIPT)
    return SimpleUploadedFile(name, photo.read() + SCRIPT.encode(), "text/html")


def _clean(path: str) -> Image.Image:
    assert SCRIPT.encode() not in Path(path).read_bytes()
    image = Image.open(path)
    assert not image.getexif() and "comment" not in image.info
    return image


@pytest.mark.django_db
def test_the_photo_of_a_member(django_capture_on_commit_callbacks: Any) -> None:
    client, me = _person("asha@example.test", "Asha")
    url = "/api/v1/me/avatar/"
    for name in ("me.html", "me.svg", "../../me.jpg", "me"):
        before = me.avatar.path if me.avatar else None
        with django_capture_on_commit_callbacks(execute=True):
            res = client.post(url, {"avatar": _photo(name)}, format="multipart")
        assert res.status_code == 200, name
        me.refresh_from_db()
        assert re.fullmatch(rf"avatars/{OURS}", me.avatar.name), name
        assert re.search(rf"/avatars/{OURS}$", res.json()["avatar_url"])
        assert _clean(me.avatar.path).size == (600, 800)  # Upright and small.
        assert before is None or not Path(before).exists()  # The one before is gone.

    page = SimpleUploadedFile("me.jpg", f"<html>{SCRIPT}</html>".encode(), "image/jpeg")
    for wrong in (page, _upload(Image.new("P", (9, 9)), "GIF")):
        assert client.post(url, {"avatar": wrong}, format="multipart").status_code == 400
    assert Path(me.avatar.path).exists()


@pytest.mark.django_db
def test_the_logo_of_a_team(django_capture_on_commit_callbacks: Any) -> None:
    client, _ = _person("ravi@example.test", "Ravi")
    game = TeamGame.objects.create(name="Any game")
    made = client.post(
        "/api/v1/teams/", {"game_id": str(game.pk), "name": "Any team"}, format="json"
    )
    team = LastingTeam.objects.get(pk=made.json()["id"])
    words = PngImagePlugin.PngInfo()
    words.add_text("Title", SCRIPT)
    clear = _upload(Image.new("RGBA", (900, 900), (0, 0, 0, 0)), "PNG", "x.html", pnginfo=words)
    before = None
    for picture, mode in ((clear, "RGBA"), (_photo("x.html"), "RGB")):
        with django_capture_on_commit_callbacks(execute=True):
            url = f"/api/v1/teams/{team.pk}/logo/"
            assert client.post(url, {"logo": picture}, format="multipart").status_code == 200
        team.refresh_from_db()
        assert re.fullmatch(rf"teams/{OUR_LOGO}", team.logo.name)
        logo = _clean(team.logo.path)
        assert (logo.mode, max(logo.size)) == (mode, 400)
        assert before is None or not Path(before).exists()
        before = team.logo.path


@pytest.mark.django_db
def test_the_pictures_of_the_website_and_of_an_event() -> None:
    admin, _ = _person("boss@example.test", "Boss", RoleAssignment.Role.ADMIN)
    event = Festival.objects.create(title="Test Meet", is_published=True)
    wide = (3000, 2000)
    res = admin.patch(
        "/api/v1/site/",
        {"cover": _photo("wide.jpg", wide), "logo": _photo("logo.jpg")},
        format="multipart",
    )
    assert res.status_code == 200, res.content
    site = SiteSettings.load()
    site.refresh_from_db()
    assert re.search(rf"/{OURS}$", site.cover.name) and re.search(rf"/{OUR_LOGO}$", site.logo.name)
    assert max(_clean(site.cover.path).size) == COVER_SIDE
    assert max(_clean(site.logo.path).size) == 400

    url = f"/api/v1/festivals/{event.slug}/"
    res = admin.patch(url, {"cover": _photo("wide.jpg", wide)}, format="multipart")
    assert res.status_code == 200, res.content
    event.refresh_from_db()
    assert re.search(rf"/{OURS}$", event.cover.name)
    assert max(_clean(event.cover.path).size) == COVER_SIDE
    # A field that is not sent changes nothing, and an empty one takes the picture away.
    assert admin.patch(url, {"title": "Test Meet 2"}, format="json").json()["cover_url"]
    assert admin.patch(url, {"cover": ""}, format="multipart").json()["cover_url"] is None


@pytest.mark.parametrize("kind", ["JPEG", "PNG", "WEBP"])
def test_a_small_file_with_a_huge_picture_is_refused(kind: str) -> None:
    most = MAX_PIXELS[kind]
    huge = _upload(Image.new("L", (8000, most // 8000 + 1)), kind)
    assert huge.size < 1_000_000
    for draw in (sanitize_private_image, portrait, cover, small_logo):
        with pytest.raises(PrivateImageError) as refused:
            draw(huge)
        assert refused.value.code == "file_too_large"


def test_a_photo_of_a_newer_phone_has_a_second_picture_in_it() -> None:
    first, second = Image.new("RGB", (1000, 500), "red"), Image.new("RGB", (100, 50), "blue")
    photo = _upload(first, "MPO", save_all=True, append_images=[second])
    assert Image.open(photo).format == "MPO"
    drawn = Image.open(portrait(photo))
    assert (drawn.format, drawn.size) == ("JPEG", (PORTRAIT_SIDE, PORTRAIT_SIDE // 2))
    red, green, blue = drawn.getpixel((9, 9))
    assert red > 200 and green < 60 and blue < 60


def test_what_is_see_through_becomes_white_in_a_photo_and_stays_in_a_logo() -> None:
    clear = Image.new("RGBA", (300, 300), (0, 0, 0, 0))
    assert Image.open(portrait(_upload(clear, "PNG"))).getpixel((9, 9)) == (255, 255, 255)
    assert Image.open(small_logo(_upload(clear, "PNG"))).getpixel((9, 9))[3] == 0


@pytest.mark.parametrize("broken", [b"", b"\x89PNG\r\n\x1a\n", b"<svg xmlns='x'></svg>", b"BM123"])
def test_what_is_no_picture_is_refused(broken: bytes) -> None:
    with pytest.raises(PrivateImageError):
        portrait(SimpleUploadedFile("me.png", broken, "image/png"))


def test_a_picture_that_ends_too_early_is_refused() -> None:
    whole = _upload(Image.effect_noise((400, 400), 60).convert("RGB"), "PNG").read()
    with pytest.raises(PrivateImageError):
        portrait(SimpleUploadedFile("me.png", whole[: len(whole) // 2], "image/png"))
