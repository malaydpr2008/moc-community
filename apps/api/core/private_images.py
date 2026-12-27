"""Cleaning a photo before it is stored: re-drawn small and without any metadata."""

from __future__ import annotations

import io
import uuid
from typing import Any

from django.core.files.base import ContentFile
from PIL import Image, ImageOps, UnidentifiedImageError

MAX_IMAGE_BYTES = 5 * 1024 * 1024
MAX_IMAGE_DIM = 2000
SMALL_WIDTH, SMALL_HEIGHT = 640, 1138  # For lists. One taken upright is as wide as the others.
LOGO_SIDE = 400  # Sharp on paper and on every phone, and quick on the first page.
ALLOWED_IMAGE_FORMATS = frozenset({"JPEG", "PNG", "WEBP"})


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


def sanitize_private_image(uploaded_file: Any) -> ContentFile:
    """Validate, EXIF-transpose, downscale, and strip all metadata purely in memory."""
    raw_bytes = _bytes_of(uploaded_file)
    try:
        with Image.open(io.BytesIO(raw_bytes)) as img:
            fmt = (img.format or "").upper()
            if fmt not in ALLOWED_IMAGE_FORMATS:
                raise PrivateImageError("invalid_image", http_status=400)
            img.load()
            transposed = ImageOps.exif_transpose(img)
            if transposed.mode in ("RGBA", "LA", "PA"):
                rgba = transposed.convert("RGBA")
                background = Image.new("RGB", rgba.size, (255, 255, 255))
                background.paste(rgba, mask=rgba.split()[-1])
                rgb_img = background
            elif transposed.mode == "P":
                rgba = transposed.convert("RGBA")
                background = Image.new("RGB", rgba.size, (255, 255, 255))
                background.paste(rgba, mask=rgba.split()[-1])
                rgb_img = background
            else:
                converted = transposed.convert("RGB")
                # Rebuild a bare RGB surface so zero EXIF/GPS/XMP/ICC info bytes survive.
                rgb_img = Image.new("RGB", converted.size)
                rgb_img.paste(converted)

            rgb_img.thumbnail((MAX_IMAGE_DIM, MAX_IMAGE_DIM), Image.Resampling.LANCZOS)
            out = io.BytesIO()
            rgb_img.save(out, format="JPEG", quality=85, optimize=True)
    except PrivateImageError:
        raise
    except (Image.DecompressionBombError, UnidentifiedImageError, OSError, ValueError) as exc:
        raise PrivateImageError("invalid_image", http_status=400) from exc

    return ContentFile(out.getvalue(), name=f"{uuid.uuid4().hex}.jpg")


def small_logo(uploaded_file: Any) -> ContentFile:
    """A logo that everybody loads. What is see-through stays so.

    It is drawn anew: a photo of a printed logo can hold the place where it was taken.
    """
    raw_bytes = _bytes_of(uploaded_file)
    try:
        with Image.open(io.BytesIO(raw_bytes)) as img:
            if (img.format or "").upper() not in ALLOWED_IMAGE_FORMATS:
                raise PrivateImageError("invalid_image", http_status=400)
            img.load()
            upright = ImageOps.exif_transpose(img)
            clear = upright.mode in ("RGBA", "LA", "PA") or "transparency" in upright.info
            drawn = upright.convert("RGBA" if clear else "RGB")
            drawn.thumbnail((LOGO_SIDE, LOGO_SIDE), Image.Resampling.LANCZOS)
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
