"""Pictures from before every picture was drawn anew: the command draws them, and only lists files
that nothing uses."""

from __future__ import annotations

import io
import os
import re
import time
from datetime import timedelta
from pathlib import Path
from typing import Any

import pytest
from django.core.files.base import ContentFile
from django.core.management import call_command
from django.utils import timezone
from PIL import Image

from accounts.models import MemberProfile
from accounts.tests.test_member_register import _person
from core.models import SiteSettings
from core.tests.test_pictures import OUR_LOGO, OURS, _clean, _photo, _upload
from events.models import (
    ActivityModule,
    EventCategory,
    EventRegistration,
    Festival,
    LastingTeam,
    Team,
    TeamGame,
    TeamMember,
)
from events.services import stored_pictures

LONG_AGO = timezone.now() - timedelta(days=2)


@pytest.fixture(autouse=True)
def _apart(settings: Any, tmp_path: Path) -> None:
    settings.MEDIA_ROOT = tmp_path


def _run(**options: Any) -> str:
    out = io.StringIO()
    call_command("clean_pictures", stdout=out, no_color=True, **options)
    return out.getvalue()


def _put(row: Any, name: str, file: str, content: bytes) -> str:
    """As the website stored it before: whatever came, under the name it had."""
    getattr(row, name).save(file, ContentFile(content), save=True)
    return getattr(row, name).path


def _file(folder: Path, name: str, hours: int) -> Path:
    path = folder / name
    path.parent.mkdir(exist_ok=True)
    path.write_bytes(b"x")
    os.utime(path, (time.time() - hours * 3600,) * 2)
    return path


def _entries(member: MemberProfile) -> tuple[EventRegistration, EventRegistration]:
    """One of their own, and one of a pair they play in."""
    game = ActivityModule.objects.create(
        festival=Festival.objects.create(title="Test Meet", is_published=True), name="Any game"
    )
    group = EventCategory.objects.create(module=game, name="Open")
    pair = Team.objects.create(category=group, name="Pair")
    TeamMember.objects.create(team=pair, member=member)
    TeamMember.objects.create(team=pair, guest_name="Somebody")
    own = EventRegistration.objects.create(category=group, member=member)
    both = EventRegistration.objects.create(category=group, team=pair)
    EventRegistration.objects.update(updated_at=LONG_AGO)
    return own, both


def _pictures(member: Any, team: Any, event: Any, site: Any) -> list[Any]:
    """A photo and a logo in turns."""
    photos = (member.avatar, event.cover, site.cover)
    logos = (team.logo, event.organizer_logo, site.logo)
    return [picture for both in zip(photos, logos, strict=True) for picture in both]


@pytest.mark.django_db
def test_what_was_stored_as_it_came_is_drawn_anew(tmp_path: Path) -> None:
    asha = MemberProfile.objects.create(full_name="Asha")
    ravi = MemberProfile.objects.create(full_name="Ravi")
    entries = _entries(asha)
    team = LastingTeam.objects.create(
        name="Any team", game=TeamGame.objects.create(name="Any game")
    )
    event, site = Festival.objects.get(), SiteSettings.load()
    clear = _upload(Image.new("RGBA", (900, 900), (0, 0, 0, 0)), "PNG").read()
    before = [
        _put(asha, "avatar", "asha.html", _photo().read()),
        _put(team, "logo", "team.png", clear),
        _put(event, "cover", "wide.jpg", _photo(size=(3000, 2000)).read()),
        _put(event, "organizer_logo", "name.png", clear),
        _put(site, "cover", "site.jpg", _photo().read()),
        _put(site, "logo", "logo.png", clear),
    ]
    fine = _put(ravi, "avatar", f"{'0a' * 16}.jpg", b"never opened")

    assert "Pictures drawn anew: 6. Already fine: 1." in _run()
    rows = (asha, team, event, site)
    for row in rows:
        row.refresh_from_db()
    pictures = _pictures(asha, team, event, site)
    for picture, name in zip(pictures, (OURS, OUR_LOGO) * 3, strict=True):
        assert re.search(rf"/{name}$", picture.name)
        _clean(picture.path)
    assert Image.open(asha.avatar.path).size == (600, 800)  # Upright and small.
    assert Image.open(team.logo.path).mode == "RGBA"
    assert not any(Path(path).exists() for path in before) and Path(fine).exists()
    # The lists on the phones fetch the new address, those of others stay.
    for entry in entries:
        entry.refresh_from_db()
        assert entry.updated_at > LONG_AGO + timedelta(days=1)

    names = [picture.name for picture in pictures]
    assert _run() == "Pictures drawn anew: 0. Already fine: 7.\n"  # It can run again.
    for row in rows:
        row.refresh_from_db()
    assert names == [picture.name for picture in _pictures(asha, team, event, site)]


@pytest.mark.django_db
def test_what_cannot_be_drawn_stays_and_is_named() -> None:
    asha = MemberProfile.objects.create(full_name="Asha")
    ravi = MemberProfile.objects.create(full_name="Ravi")
    broken = _put(asha, "avatar", "broken.jpg", b"no picture")
    Path(_put(ravi, "avatar", "gone.jpg", b"x")).unlink()
    said = _run()
    assert "Pictures drawn anew: 0." in said and "please look at them: 2" in said
    assert "- avatars/broken.jpg (Asha): not drawn: invalid_image" in said
    assert "- avatars/gone.jpg (Ravi): no file" in said
    assert Path(broken).exists()
    asha.refresh_from_db()
    assert asha.avatar.name == "avatars/broken.jpg"


@pytest.mark.django_db
def test_two_with_the_same_file_both_keep_their_picture() -> None:
    first = MemberProfile.objects.create(full_name="Asha")
    path = _put(first, "avatar", "same.jpg", _photo().read())
    second = MemberProfile.objects.create(full_name="Ravi", avatar=first.avatar.name)
    assert "Pictures drawn anew: 2." in _run()
    for member in (first, second):
        member.refresh_from_db()
        _clean(member.avatar.path)
    assert first.avatar.name != second.avatar.name and not Path(path).exists()


@pytest.mark.django_db
def test_a_picture_that_somebody_changes_in_this_moment_stays(monkeypatch: Any) -> None:
    asha = MemberProfile.objects.create(full_name="Asha")
    _put(asha, "avatar", "old.jpg", _photo().read())
    draw = stored_pictures.portrait

    def _meanwhile(source: Any) -> ContentFile:
        MemberProfile.objects.filter(pk=asha.pk).update(avatar="avatars/newer.jpg")
        return draw(source)

    pictures = ((MemberProfile, "avatar", _meanwhile),)
    monkeypatch.setattr(stored_pictures, "PICTURES", pictures)
    assert stored_pictures.draw_anew().drawn == 0
    asha.refresh_from_db()
    assert asha.avatar.name == "avatars/newer.jpg"
    folder = Path(asha.avatar.path).parent
    assert [file.name for file in folder.iterdir()] == ["old.jpg"]  # And nothing new is left over.


@pytest.mark.django_db
def test_files_that_nothing_uses_are_deleted_only_when_asked(tmp_path: Path) -> None:
    asha = MemberProfile.objects.create(full_name="Asha")
    used = Path(_put(asha, "avatar", f"{'0b' * 16}.jpg", b"x"))
    os.utime(used, (0, 0))
    old = [_file(tmp_path / "avatars", "old.html", 5), _file(tmp_path / "teams", "old.png", 5)]
    fresh = _file(tmp_path / "avatars", "fresh.jpg", 0)  # Its row comes in a moment.
    elsewhere = _file(tmp_path / "private", "proof.jpg", 5)

    said = _run()
    assert "Files that nothing uses: 2" in said
    assert "- avatars/old.html\n- teams/old.png\n" in said and "--delete-unused" in said
    assert "fresh" not in said and "proof" not in said
    assert all(path.exists() for path in (*old, used, fresh, elsewhere))

    assert "Deleted, because nothing uses them: 2" in _run(delete_unused=True)
    assert not any(path.exists() for path in old)
    assert all(path.exists() for path in (used, fresh, elsewhere))


@pytest.mark.django_db
def test_another_photo_of_a_member_reaches_the_lists_on_the_phones() -> None:
    client, asha = _person("asha@example.test", "Asha")
    entries = _entries(asha)
    res = client.post("/api/v1/me/avatar/", {"avatar": _photo()}, format="multipart")
    assert res.status_code == 200
    for entry in entries:
        entry.refresh_from_db()
        assert entry.updated_at > LONG_AGO + timedelta(days=1)
