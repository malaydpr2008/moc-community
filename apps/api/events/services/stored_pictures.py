"""The pictures of people, teams, events and of the website, as they lie on the disk.

A new one is drawn anew when it comes in (``core/private_images.py``). Those from before are as they
were brought: large, and with what the phone wrote into them.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from datetime import timedelta
from pathlib import PurePosixPath
from typing import Any

from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from django.db.models import Q, QuerySet
from django.utils import timezone

from accounts.models import MemberProfile
from core.models import SiteSettings
from core.private_images import PrivateImageError, cover, portrait, small_logo
from events.models import EventRegistration, Festival, LastingTeam

# Every field with a picture that everybody may load, and how such a picture is drawn.
PICTURES: tuple[tuple[Any, str, Callable[[Any], ContentFile]], ...] = (
    (MemberProfile, "avatar", portrait),
    (LastingTeam, "logo", small_logo),
    (Festival, "cover", cover),
    (Festival, "organizer_logo", small_logo),
    (SiteSettings, "logo", small_logo),
    (SiteSettings, "cover", cover),
)
# The names that ``core/private_images.py`` gives.
OURS = re.compile(r"(?:[0-9a-f]{32}\.jpg|logo-[0-9a-f]{12}\.(?:png|jpg))")
FRESH = timedelta(hours=1)  # A file is there a moment before its row.


@dataclass
class Found:
    drawn: int = 0
    fine: int = 0
    stays: list[str] = field(default_factory=list)


def changed_for(member_ids: Iterable[Any]) -> None:
    """Phones keep the address of somebody's picture with the entry: they have to fetch it again."""
    people = list(member_ids)
    entries = EventRegistration.objects.filter(
        Q(member_id__in=people) | Q(team__members__member_id__in=people)
    )
    EventRegistration.objects.filter(pk__in=set(entries.values_list("pk", flat=True))).update(
        updated_at=timezone.now()
    )


def _rows(model: Any, name: str) -> QuerySet[Any]:
    return model._base_manager.exclude(**{name: ""}).exclude(**{f"{name}__isnull": True})


def _in_use() -> set[str]:
    named = (_rows(model, name).values_list(name, flat=True) for model, name, _ in PICTURES)
    return {file for files in named for file in files}


def draw_anew() -> Found:
    """Draw every stored picture that is not one of ours yet. It can run again at any time."""
    found = Found()
    before: set[str] = set()
    people: list[Any] = []
    for model, name, draw in PICTURES:
        for row in _rows(model, name).order_by("pk"):
            file = getattr(row, name)
            old = file.name
            if OURS.fullmatch(PurePosixPath(old).name):
                found.fine += 1
                continue
            try:
                with file.open("rb") as source:
                    new = draw(source)
            except (OSError, PrivateImageError) as problem:
                why = "no file" if isinstance(problem, OSError) else f"not drawn: {problem}"
                found.stays.append(f"{old} ({row}): {why}")
                continue
            file.save(new.name, new, save=False)
            same = model._base_manager.filter(pk=row.pk, **{name: old})
            if not same.update(**{name: file.name, "updated_at": timezone.now()}):
                default_storage.delete(file.name)  # Somebody gave another one in this moment.
                continue
            found.drawn += 1
            before.add(old)
            if model is MemberProfile:
                people.append(row.pk)
    changed_for(people)
    for old in before - _in_use():
        default_storage.delete(old)
    return found


def unused() -> list[str]:
    """Files beside these pictures that no row names any more."""
    there: list[str] = []
    for folder in sorted({model._meta.get_field(name).upload_to for model, name, _ in PICTURES}):
        try:
            there += [f"{folder}{file}" for file in default_storage.listdir(folder)[1]]
        except FileNotFoundError:
            continue
    used, now = _in_use(), timezone.now()
    return [
        file
        for file in sorted(there)
        if file not in used and now - default_storage.get_modified_time(file) > FRESH
    ]
