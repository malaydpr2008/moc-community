"""Serializers for core system endpoints."""

from rest_framework import serializers

from core.models import SiteSettings


class HealthChecksSerializer(serializers.Serializer):
    database = serializers.ChoiceField(choices=["ok", "error"])
    cache = serializers.ChoiceField(choices=["ok", "error"])


class HealthStatusSerializer(serializers.Serializer):
    status = serializers.ChoiceField(choices=["healthy", "unhealthy"])
    service = serializers.CharField()
    version = serializers.CharField()
    timestamp = serializers.DateTimeField()
    checks = HealthChecksSerializer()


MAX_SITE_IMAGE_BYTES = 5 * 1024 * 1024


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
            "contact_phone",
            "whatsapp",
            "is_default",
            "updated_at",
        ]
        read_only_fields = ["updated_at"]

    def get_logo_url(self, obj) -> str | None:  # noqa: ANN001
        return _absolute(self.context.get("request"), obj.logo)

    def get_cover_url(self, obj) -> str | None:  # noqa: ANN001
        return _absolute(self.context.get("request"), obj.cover)

    def _check_image(self, value):  # noqa: ANN001, ANN202
        if value is not None and value.size > MAX_SITE_IMAGE_BYTES:
            raise serializers.ValidationError("The picture must be 5 MB or smaller.")
        return value

    def validate_logo(self, value):  # noqa: ANN001, ANN201
        return self._check_image(value)

    def validate_cover(self, value):  # noqa: ANN001, ANN201
        return self._check_image(value)

    def validate_name_en(self, value: str) -> str:
        if not value.strip():
            raise serializers.ValidationError("The name can't be empty.")
        return value.strip()

    def validate_name_hi(self, value: str) -> str:
        if not value.strip():
            raise serializers.ValidationError("The name can't be empty.")
        return value.strip()
