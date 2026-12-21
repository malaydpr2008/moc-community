"""Root URL configuration for moc-community API."""

from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.http import HttpResponseNotFound
from django.urls import include, path, re_path
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView

from core.views import HealthCheckView, SiteSettingsView


def _block_private_media(_request, *_args, **_kwargs):
    return HttpResponseNotFound("Not found")


urlpatterns = [
    path("admin/", admin.site.urls),
    path("accounts/", include("allauth.urls")),
    path("api/v1/health/", HealthCheckView.as_view(), name="health-check"),
    path("api/v1/site/", SiteSettingsView.as_view(), name="site-settings"),
    path("api/v1/", include("accounts.urls")),
    path("api/v1/", include("sync_engine.urls")),
    path("api/v1/", include("events.urls")),
    path("api/schema/", SpectacularAPIView.as_view(), name="schema"),
    path("api/docs/", SpectacularSwaggerView.as_view(url_name="schema"), name="swagger-ui"),
]

if settings.DEBUG:
    urlpatterns += [
        re_path(r"^media/private/", _block_private_media),
    ]
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
