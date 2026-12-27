"""Spec 080: the photos of a story. The first one is in the post itself, up to four more beside it.

Everything is drawn anew and without its metadata. A file goes as soon as nothing shows it any
more, so a wrong photo is really gone."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any
from uuid import UUID

from django.core.files.base import ContentFile
from django.db import transaction
from django.db.models.fields.files import FieldFile
from django.db.models.signals import post_delete
from django.dispatch import receiver

from accounts.models import MemberProfile
from core.private_images import PrivateImageError, ratio_of, sanitize_private_image, small_copy
from events.models import EntryPhoto, Festival, NewsPhoto, NewsPost
from events.services import entry_photos, news
from events.services.news import NewsError

MORE = 4


@dataclass(frozen=True)
class Picture:
    large: ContentFile
    small: ContentFile
    ratio: int


def picture(festival: Festival, upload: Any, entry_photo: UUID | None) -> Picture | None:
    """What was sent: a file, or a photo of a participant that is on the site already."""
    if entry_photo is not None:
        shown = entry_photos.shown().filter(**{entry_photos.EVENT: festival})
        found = shown.filter(pk=entry_photo).first()
        if found is None:
            raise NewsError("photo_gone", 409)
        return _copy(found)
    if upload is None:
        return None
    try:
        clean = sanitize_private_image(upload)
    except PrivateImageError as exc:
        raise NewsError(exc.code, exc.http_status) from exc
    return Picture(clean, small_copy(clean), ratio_of(clean))


def _copy(photo: EntryPhoto) -> Picture:
    """A copy of its own: the photo of the participant can go without the one of the story."""
    files = []
    for file in (photo.photo, photo.photo_small):
        try:
            with file.open("rb") as opened:
                files.append(ContentFile(opened.read(), name="photo.jpg"))
        except OSError as exc:
            raise NewsError("photo_gone", 409) from exc
    large, small = files
    return Picture(large, small, photo.ratio or ratio_of(large))


def put_first(post: NewsPost, new: Picture) -> None:
    """Into the post, which is not saved here."""
    post.photo_ratio = new.ratio
    post.photo_small.save("small.jpg", new.small, save=False)
    post.photo.save("photo.jpg", new.large, save=False)


def drop_now(*files: FieldFile) -> None:
    """For files of something that was not saved."""
    for file in files:
        if file:
            file.storage.delete(file.name)


def drop_later(*files: FieldFile) -> None:
    """Once the change is really saved."""
    for storage, name in [(f.storage, f.name) for f in files if f]:
        transaction.on_commit(lambda s=storage, n=name: s.delete(n), robust=True)


@receiver(post_delete, sender=NewsPhoto)
def _drop_files(instance: NewsPhoto, **_: Any) -> None:
    """The files go with the row, however it goes."""
    drop_later(instance.photo, instance.photo_small)


# ---- After it was sent -------------------------------------------------------------------------


def change_first(
    post: NewsPost, new: Picture, version: int, actor: MemberProfile, words: dict[str, str]
) -> NewsPost:
    """Another first photo, for example when it shows the wrong person. The old one is deleted, and
    with it the words below it."""
    try:
        with transaction.atomic():
            post = news.lock(post.pk, version)
            drop_later(post.photo, post.photo_small)  # First: the fields get other names now.
            put_first(post, new)
            post.caption, post.caption_hi = words.get("caption", ""), words.get("caption_hi", "")
            news.corrected(post, actor, {"photo": True})
    except Exception:
        # Only what this request wrote. The files of the saved post stay.
        saved = NewsPost.objects.filter(pk=post.pk).values_list("photo", "photo_small").first()
        for file in (post.photo, post.photo_small):
            if file and file.name not in (saved or ()):
                drop_now(file)
        raise
    return post


@transaction.atomic
def remove_first(post: NewsPost, version: int, actor: MemberProfile) -> NewsPost:
    """The next photo moves up."""
    post = news.lock(post.pk, version)
    if not post.photo:
        raise NewsError("changed", 409)
    drop_later(post.photo, post.photo_small)
    following = post.more_photos.first()
    if following is None:
        if not news.has_words(post):
            raise NewsError("words_missing")
        post.photo = post.photo_small = post.caption = post.caption_hi = ""
        post.photo_ratio = None
    else:
        post.photo, post.photo_small = following.photo.name, following.photo_small.name
        post.photo_ratio = following.ratio
        post.caption, post.caption_hi = following.caption, following.caption_hi
        following.photo = following.photo_small = ""  # They belong to the post now.
        following.delete()
    return news.corrected(post, actor, {"photo": False})


def add(
    post: NewsPost, photo_id: UUID, new: Picture, words: dict[str, str], actor: MemberProfile
) -> NewsPost:
    """One more. Sending it again changes nothing."""
    before = NewsPhoto.objects.filter(pk=photo_id).first()
    if before is not None:
        if before.post_id != post.pk:
            raise NewsError("already_used", 409)
        return before.post
    photo = NewsPhoto(pk=photo_id, post=post, ratio=new.ratio, **words)
    try:
        photo.photo_small.save("small.jpg", new.small, save=False)
        photo.photo.save("photo.jpg", new.large, save=False)
        with transaction.atomic():
            # Two photos in the same moment are counted one after the other.
            post = news.lock(post.pk)
            if post.more_photos.count() >= MORE:
                raise NewsError("photos_full", 409)
            photo.save(force_insert=True)
            news.corrected(post, actor, {"photo": True})
    except Exception:
        drop_now(photo.photo, photo.photo_small)
        raise
    return post


@transaction.atomic
def change_words(photo: NewsPhoto, words: dict[str, str], actor: MemberProfile) -> NewsPost:
    post = news.lock(photo.post_id)
    for key, value in words.items():
        setattr(photo, key, value)
    photo.save(update_fields=list(words))
    return news.corrected(post, actor, words)


@transaction.atomic
def remove(photo: NewsPhoto, actor: MemberProfile) -> NewsPost:
    post = news.lock(photo.post_id)
    photo.delete()
    return news.corrected(post, actor, {"photo": False})
