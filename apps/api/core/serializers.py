"""Serializers for core system endpoints."""

from collections.abc import Callable
from typing import Any

from rest_framework import serializers

from core.models import SiteSettings
from core.private_images import PrivateImageError, cover, small_logo
from core.whatsapp import LinkError, channel_link, group_link


class HealthChecksSerializer(serializers.Serializer):
    database = serializers.ChoiceField(choices=["ok", "error"])
    cache = serializers.ChoiceField(choices=["ok", "error"])


class HealthStatusSerializer(serializers.Serializer):
    status = serializers.ChoiceField(choices=["healthy", "unhealthy"])
    service = serializers.CharField()
    version = serializers.CharField()
    timestamp = serializers.DateTimeField()
    checks = HealthChecksSerializer()


def drawn_anew(picture: Any, draw: Callable[[Any], Any]) -> Any:
    """For the check of a picture that somebody sends: only a clean copy is ever stored."""
    if picture is None:
        return None
    try:
        return draw(picture)
    except PrivateImageError as exc:
        raise serializers.ValidationError("Choose a JPG or PNG picture up to 5 MB.") from exc


def _absolute(request, field) -> str | None:  # noqa: ANN001
    if not field:
        return None
    url = field.url
    return request.build_absolute_uri(url) if request is not None else url


class SiteSettingsSerializer(serializers.ModelSerializer):
    """Public site settings (spec 015); Admins send the same fields to change them."""

    logo = serializers.ImageField(write_only=True, required=False, allow_null=True)
    cover = serializers.ImageField(write_only=True, required=False, allow_null=True)
    logo_url = serializers.SerializerMethodField()
    cover_url = serializers.SerializerMethodField()
    is_default = serializers.BooleanField(read_only=True)

    class Meta:
        model = SiteSettings
        fields = [
            "name_en",
            "name_hi",
            "short_name",
            "tagline_en",
            "tagline_hi",
            "logo",
            "cover",
            "logo_url",
            "cover_url",
            "about_en",
            "about_hi",
            "platform_line_en",
            "platform_line_hi",
            "purpose_en",
            "purpose_hi",
            "contact_phone",
            "whatsapp",
            "whatsapp_channel",
            "whatsapp_group",
            "coverage_front_page",
            "coverage_always",
            "is_default",
            "updated_at",
        ]
        read_only_fields = ["updated_at"]

    def get_logo_url(self, obj) -> str | None:  # noqa: ANN001
        return _absolute(self.context.get("request"), obj.logo)

    def get_cover_url(self, obj) -> str | None:  # noqa: ANN001
        return _absolute(self.context.get("request"), obj.cover)

    def validate_logo(self, value):  # noqa: ANN001, ANN201
        return drawn_anew(value, small_logo)

    def validate_cover(self, value):  # noqa: ANN001, ANN201
        return drawn_anew(value, cover)

    def validate_name_en(self, value: str) -> str:
        return value.strip()

    def validate_name_hi(self, value: str) -> str:
        return value.strip()

    def validate_whatsapp_channel(self, value: str) -> str:
        try:
            return channel_link(value)
        except LinkError as exc:
            message = (
                "This is a group link. It cannot be saved as the channel."
                if exc.code == "channel_is_group"
                else "Paste the link of the channel. It starts with https://whatsapp.com/channel/"
            )
            raise serializers.ValidationError(message, code=exc.code) from exc

    def validate_whatsapp_group(self, value: str) -> str:
        try:
            return group_link(value)
        except LinkError as exc:
            message = (
                "This is a channel link. It cannot be saved as the group."
                if exc.code == "group_is_channel"
                else "Paste the link of the group. It starts with https://chat.whatsapp.com/"
            )
            raise serializers.ValidationError(message, code=exc.code) from exc

    def validate(self, attrs):  # noqa: ANN001, ANN201
        # Spec 020: English, Hindi or both, but not neither (once the Admin touches a name).
        if "name_en" in attrs or "name_hi" in attrs:
            en = attrs.get("name_en", self.instance.name_en if self.instance else "")
            hi = attrs.get("name_hi", self.instance.name_hi if self.instance else "")
            if not (en or hi):
                message = "Fill at least one: English or Hindi."
                raise serializers.ValidationError({"name_en": message, "name_hi": message})
        return attrs
