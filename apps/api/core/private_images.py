"""Cleaning a picture before it is stored: drawn anew, small, and without what the camera wrote
into it (the place, the time, the phone). Every picture that people bring in goes through here, and
gets a name of our own: the name decides what a browser takes a file for."""

from __future__ import annotations

import io
import threading
import uuid
from collections.abc import Iterable
from typing import Any

from django.core.files.base import ContentFile
from django.db import transaction
from PIL import Image, ImageOps, UnidentifiedImageError

MAX_IMAGE_BYTES = 5 * 1024 * 1024
MAX_IMAGE_DIM = 2000
PORTRAIT_SIDE = 800  # Somebody's own photo: a small round picture nearly everywhere.
COVER_SIDE = 1600  # As wide as the page of a computer. Everybody loads it.
SMALL_WIDTH, SMALL_HEIGHT = 640, 1138  # For lists. One taken upright is as wide as the others.
LOGO_SIDE = 400  # Sharp on paper and on every phone, and quick on the first page.
# What may come in, and with how many pixels: a small file can hold a huge picture, which would
# take all the memory of the server. A JPEG is read small at once, the others only whole. "MPO" is
# the JPEG of a newer phone, with a second picture behind the first for its bright screen.
MAX_PIXELS = {"JPEG": 25_000_000, "MPO": 25_000_000, "PNG": 16_000_000, "WEBP": 16_000_000}
# For the same reason each process works on one picture at a time.
_one_at_a_time = threading.Lock()


class PrivateImageError(Exception):
    def __init__(self, code: str, *, http_status: int = 400, **params: Any) -> None:
        super().__init__(code)
        self.code = code
        self.http_status = http_status
        self.params = params


def _bytes_of(uploaded_file: Any) -> bytes:
    if uploaded_file is None:
        raise PrivateImageError("image_required", http_status=400)

    declared_size = getattr(uploaded_file, "size", None)
    if isinstance(declared_size, int) and declared_size > MAX_IMAGE_BYTES:
        raise PrivateImageError("file_too_large", http_status=400, max_bytes=MAX_IMAGE_BYTES)

    if hasattr(uploaded_file, "seek"):
        uploaded_file.seek(0)
    raw_bytes = uploaded_file.read(MAX_IMAGE_BYTES + 1)
    if not raw_bytes:
        raise PrivateImageError("invalid_image", http_status=400)
    if len(raw_bytes) > MAX_IMAGE_BYTES:
        raise PrivateImageError("file_too_large", http_status=400, max_bytes=MAX_IMAGE_BYTES)
    return raw_bytes


def _open(uploaded_file: Any) -> Image.Image:
    img = Image.open(io.BytesIO(_bytes_of(uploaded_file)))
    most = MAX_PIXELS.get((img.format or "").upper())
    if most is None:
        raise PrivateImageError("invalid_image", http_status=400)
    if img.width * img.height > most:
        raise PrivateImageError("file_too_large", http_status=400, max_bytes=MAX_IMAGE_BYTES)
    return img


def _is_clear(img: Image.Image) -> bool:
    return img.mode in ("RGBA", "LA", "PA") or "transparency" in img.info


def _small_and_upright(img: Image.Image, side: int) -> Image.Image:
    """Small first and upright then: a photo of a phone needs much less memory that way."""
    img.draft("RGB", (side, side))
    mode = "RGBA" if _is_clear(img) else "RGB"
    small = img if img.mode == mode else img.convert(mode)
    small.thumbnail((side, side), Image.Resampling.LANCZOS)
    return ImageOps.exif_transpose(small)


def sanitize_private_image(uploaded_file: Any, side: int = MAX_IMAGE_DIM) -> ContentFile:
    """A photo as JPEG, on white where it was see-through."""
    try:
        with _one_at_a_time, _open(uploaded_file) as img:
            drawn = _small_and_upright(img, side)
            # A new surface, so that nothing of the old file comes along.
            bare = Image.new("RGB", drawn.size, (255, 255, 255))
            bare.paste(drawn, mask=drawn.split()[-1] if drawn.mode == "RGBA" else None)
            out = io.BytesIO()
            bare.save(out, format="JPEG", quality=85, optimize=True)
    except (Image.DecompressionBombError, UnidentifiedImageError, OSError, ValueError) as exc:
        raise PrivateImageError("invalid_image", http_status=400) from exc
    return ContentFile(out.getvalue(), name=f"{uuid.uuid4().hex}.jpg")


def portrait(uploaded_file: Any) -> ContentFile:
    """The photo that somebody has of themself on their card."""
    return sanitize_private_image(uploaded_file, PORTRAIT_SIDE)


def cover(uploaded_file: Any) -> ContentFile:
    """The wide picture of an event or of the website."""
    return sanitize_private_image(uploaded_file, COVER_SIDE)


def small_logo(uploaded_file: Any) -> ContentFile:
    """A logo that everybody loads. What is see-through stays so."""
    try:
        with _one_at_a_time, _open(uploaded_file) as img:
            drawn = _small_and_upright(img, LOGO_SIDE)
            clear = drawn.mode == "RGBA"
            bare = Image.new(drawn.mode, drawn.size)
            bare.paste(drawn)
            out = io.BytesIO()
            if clear:
                bare.save(out, format="PNG", optimize=True)
            else:
                bare.save(out, format="JPEG", quality=88, optimize=True)
    except (Image.DecompressionBombError, UnidentifiedImageError, OSError, ValueError) as exc:
        raise PrivateImageError("invalid_image", http_status=400) from exc
    name = f"logo-{uuid.uuid4().hex[:12]}.{'png' if clear else 'jpg'}"
    return ContentFile(out.getvalue(), name=name)


def delete_files(files: Iterable[Any]) -> None:
    """Pictures leave the disk only after the change is really saved."""
    for file in [f for f in files if f]:
        name, storage = file.name, file.storage
        transaction.on_commit(lambda n=name, s=storage: s.delete(n), robust=True)


def small_copy(photo: ContentFile) -> ContentFile:
    """The copy for lists, of a photo that is already clean."""
    photo.seek(0)
    with Image.open(io.BytesIO(photo.read())) as img:
        img.thumbnail((SMALL_WIDTH, SMALL_HEIGHT), Image.Resampling.LANCZOS)
        out = io.BytesIO()
        img.save(out, format="JPEG", quality=80, optimize=True)
    photo.seek(0)
    return ContentFile(out.getvalue(), name="small.jpg")


def ratio_of(photo: ContentFile) -> int:
    """100 times the width over the height of a photo that is already clean. At most 1000: a page
    cuts a thin strip anyway."""
    photo.seek(0)
    with Image.open(photo) as img:
        width, height = img.size
    photo.seek(0)
    return min(1000, round(100 * width / height))
