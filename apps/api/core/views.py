"""Core system views including dependency-aware health check."""

from datetime import UTC, datetime

from django.conf import settings
from django.core.cache import cache
from django.db import connection
from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.permissions import AllowAny
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.permissions import IsGlobalAdmin
from core.models import SiteSettings
from core.serializers import HealthStatusSerializer, SiteSettingsSerializer
from events.services.volunteers import is_team_group


def check_database() -> bool:
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
            cursor.fetchone()
        return True
    except Exception:
        return False


def check_cache() -> bool:
    try:
        key = "moc_community:health_ping"
        cache.set(key, "ok", timeout=5)
        return cache.get(key) == "ok"
    except Exception:
        return False


class HealthCheckView(APIView):
    """Public service health endpoint verifying isolated DB and cache reachability."""

    permission_classes = [AllowAny]
    authentication_classes = []

    @extend_schema(
        operation_id="getHealthStatus",
        summary="Service and dependency health check",
        tags=["System"],
        responses={
            200: HealthStatusSerializer,
            503: HealthStatusSerializer,
        },
    )
    def get(self, request: Request) -> Response:
        db_ok = check_database()
        cache_ok = check_cache()
        healthy = db_ok and cache_ok

        payload = {
            "status": "healthy" if healthy else "unhealthy",
            "service": getattr(settings, "SERVICE_NAME", "moc-community-api"),
            "version": getattr(settings, "API_VERSION", "0.1.0"),
            "timestamp": datetime.now(UTC).isoformat().replace("+00:00", "Z"),
            "checks": {
                "database": "ok" if db_ok else "error",
                "cache": "ok" if cache_ok else "error",
            },
        }
        serializer = HealthStatusSerializer(data=payload)
        serializer.is_valid(raise_exception=True)
        http_status = status.HTTP_200_OK if healthy else status.HTTP_503_SERVICE_UNAVAILABLE
        return Response(serializer.data, status=http_status)


class SiteSettingsView(APIView):
    """GET for everyone; PATCH (JSON or multipart with logo/cover) for global Admins (spec 015)."""

    permission_classes = [AllowAny]

    @extend_schema(
        operation_id="getSiteSettings",
        summary="The samaj's name, logo, cover, about text and contact",
        tags=["Site"],
        responses={200: SiteSettingsSerializer},
    )
    def get(self, request: Request) -> Response:
        serializer = SiteSettingsSerializer(SiteSettings.load(), context={"request": request})
        return Response(serializer.data)

    @extend_schema(
        operation_id="updateSiteSettings",
        summary="Change the site settings (global Admin)",
        tags=["Site"],
        request=SiteSettingsSerializer,
        responses={200: SiteSettingsSerializer},
    )
    def patch(self, request: Request) -> Response:
        if not IsGlobalAdmin().has_permission(request, self):
            return Response(
                {"detail": "Only Admins can change the site settings."},
                status=status.HTTP_403_FORBIDDEN,
            )
        settings_obj = SiteSettings.load()
        serializer = SiteSettingsSerializer(
            settings_obj, data=request.data, partial=True, context={"request": request}
        )
        serializer.is_valid(raise_exception=True)
        if is_team_group(serializer.validated_data.get("whatsapp_group", "")):
            detail = "This is a group of volunteers. Everybody would see their phone numbers."
            return Response(
                {"code": "group_of_volunteers", "detail": detail}, status=status.HTTP_409_CONFLICT
            )
        for field in ("logo", "cover"):
            if field in serializer.validated_data and serializer.validated_data[field] is None:
                getattr(settings_obj, field).delete(save=False)
        serializer.save()
        return Response(serializer.data)
