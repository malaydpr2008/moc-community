"""The organization that runs an event has a name and a picture apart from those of the site."""

from __future__ import annotations

import importlib
import io
from pathlib import Path
from typing import Any

import pytest
from django.apps import apps
from django.core.cache import cache
from django.core.files.base import ContentFile
from django.core.files.uploadedfile import SimpleUploadedFile
from PIL import Image
from rest_framework.test import APIClient

from accounts.models import RoleAssignment
from accounts.services.roles import assign_role
from accounts.tests.test_member_register import _person
from core.models import SiteSettings
from events.models import Festival

pytestmark = pytest.mark.django_db
NAMES = {"organizer_name": "Test Society", "organizer_name_hi": "परीक्षा समिति"}


@pytest.fixture(autouse=True)
def _apart(settings: Any, tmp_path: Path) -> Any:
    settings.MEDIA_ROOT = tmp_path
    cache.clear()
    yield
    cache.clear()


@pytest.fixture
def admin() -> APIClient:
    return _person("admin@example.test", "Boss", RoleAssignment.Role.ADMIN)[0]


@pytest.fixture
def event() -> Festival:
    return Festival.objects.create(title="Test Meet", is_published=True)


def _picture(colour: str = "red", name: str = "emblem.png") -> SimpleUploadedFile:
    return _file(Image.new("RGB", (40, 40), colour), "PNG", name)


def _file(image: Image.Image, kind: str, name: str = "", **more: Any) -> SimpleUploadedFile:
    out = io.BytesIO()
    image.save(out, format=kind, **more)
    ending = kind.lower()
    return SimpleUploadedFile(name or f"emblem.{ending}", out.getvalue(), f"image/{ending}")


def _url(event: Festival) -> str:
    return f"/api/v1/festivals/{event.slug}/"


def _shown(event: Festival) -> dict[str, Any]:
    """What a visitor gets."""
    return APIClient().get(_url(event)).json()


def test_an_event_has_the_name_and_the_picture_of_its_organization(
    admin: APIClient, event: Festival
) -> None:
    assert _shown(event)["organizer_logo_url"] is None

    form = {**NAMES, "organizer_logo": _picture()}
    assert admin.patch(_url(event), form, format="multipart").status_code == 200
    seen = _shown(event)
    assert {name: seen[name] for name in NAMES} == NAMES
    assert seen["organizer_logo_url"].startswith("/media/festivals/logo-")
    assert "organizer_logo" not in seen

    # Another name leaves the picture, and the site's own logo has nothing to do with it.
    SiteSettings.load().logo.save("site.png", _picture("blue"))
    changed = admin.patch(_url(event), {"organizer_name": "Test Union"}, format="json")
    assert changed.json()["organizer_logo_url"] == seen["organizer_logo_url"]

    # The form of the settings sends an empty field for "no picture".
    gone = admin.patch(_url(event), {**NAMES, "organizer_logo": ""}, format="multipart")
    assert (gone.status_code, gone.json()["organizer_logo_url"]) == (200, None)
    assert {name: _shown(event)[name] for name in NAMES} == NAMES


def test_a_large_photo_becomes_a_small_logo_without_what_the_phone_wrote_into_it(
    admin: APIClient, event: Festival
) -> None:
    def saved(picture: SimpleUploadedFile) -> Image.Image:
        answer = admin.patch(_url(event), {"organizer_logo": picture}, format="multipart")
        assert answer.status_code == 200
        event.refresh_from_db()
        return Image.open(event.organizer_logo.path)

    notes = Image.Exif()
    notes[0x0112] = 6  # Taken upright: the picture lies on its side in the file.
    notes[0x010E] = "a private note"
    notes.get_ifd(0x8825)[1] = "N"
    photo = _file(Image.new("RGB", (3000, 1500), "red"), "JPEG", exif=notes, quality=95)
    assert b"a private note" in photo.read()
    photo.seek(0)
    logo = saved(photo)
    assert (logo.format, logo.size) == ("JPEG", (200, 400))
    assert not logo.getexif()
    assert b"private" not in Path(event.organizer_logo.path).read_bytes()

    # On the colour of the first page a see-through logo must not get a white box.
    drawn = Image.new("RGBA", (800, 800), (0, 0, 0, 0))
    drawn.paste((255, 0, 0, 255), (200, 200, 600, 600))
    logo = saved(_file(drawn, "PNG"))
    assert (logo.format, logo.mode, logo.size) == ("PNG", "RGBA", (400, 400))
    assert (logo.getpixel((5, 5))[3], logo.getpixel((200, 200))[3]) == (0, 255)


def test_the_picture_is_checked_and_only_site_admins_change_it(
    admin: APIClient, event: Festival
) -> None:
    big = SimpleUploadedFile("big.png", _picture().read() + b"0" * 5 * 1024 * 1024, "image/png")
    drawing = _file(Image.new("P", (40, 40)), "GIF")
    for wrong in (big, drawing, SimpleUploadedFile("list.png", b"no picture", "image/png")):
        answer = admin.patch(_url(event), {"organizer_logo": wrong}, format="multipart")
        assert answer.status_code == 400
        assert set(answer.json()) >= {"organizer_logo"}

    # The settings of an event belong to the site admins (spec 061): its own admins run it.
    member = _person("member@example.test", "Member")[0]
    runs_it, profile = _person("event@example.test", "Runs It")[:2]
    assign_role(profile, RoleAssignment.Role.EVENT_ADMIN, scope_festival_id=event.id)
    for other in (runs_it, member, APIClient()):
        answer = other.patch(_url(event), {"organizer_logo": _picture()}, format="multipart")
        assert answer.status_code in (401, 403)
    assert not Festival.objects.get().organizer_logo


def test_the_picture_leaves_with_its_event(
    admin: APIClient,
    event: Festival,
    django_capture_on_commit_callbacks: Any,
) -> None:
    event.organizer_logo.save("emblem.png", _picture())
    file = Path(event.organizer_logo.path)
    assert file.exists()
    url = f"{_url(event)}delete/"
    asked = {"confirm": event.title, "seen": admin.get(url).json()["seen"]}
    with django_capture_on_commit_callbacks(execute=True):
        assert admin.post(url, asked, format="json").status_code == 200
    assert not file.exists()


def test_the_papers_of_the_events_there_are_keep_the_picture_of_today(event: Festival) -> None:
    step = importlib.import_module("events.migrations.0063_picture_of_the_organizer")
    Festival.objects.filter(pk=event.pk).update(**NAMES)
    unnamed = Festival.objects.create(title="No Name", is_published=True)
    site = SiteSettings.load()

    step.keep_the_picture(apps, None)  # A site without a logo.
    assert not Festival.objects.exclude(organizer_logo="").exclude(organizer_logo=None).exists()

    site.logo.save("today.png", _picture("red"))
    site.refresh_from_db()
    today = Path(site.logo.path)
    step.keep_the_picture(apps, None)
    event.refresh_from_db()
    unnamed.refresh_from_db()
    assert Path(event.organizer_logo.path).read_bytes() == today.read_bytes()
    assert not unnamed.organizer_logo  # Its papers show the name and the logo of the site.

    # The site gets another logo, and its old file goes: the event keeps its own copy.
    site.logo.delete()
    site.logo.save("new.png", _picture("blue"))
    assert not today.exists()
    assert Path(event.organizer_logo.path).exists()


def test_a_lost_logo_file_does_not_stop_the_update(event: Festival) -> None:
    step = importlib.import_module("events.migrations.0063_picture_of_the_organizer")
    Festival.objects.filter(pk=event.pk).update(**NAMES)
    site = SiteSettings.load()
    site.logo.save("today.png", ContentFile(b"x"))
    Path(site.logo.path).unlink()
    step.keep_the_picture(apps, None)
    assert _shown(event)["organizer_logo_url"] is None
