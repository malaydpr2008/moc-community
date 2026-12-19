"""Site-wide settings (spec 015): the samaj describes itself here, nothing fixed in code."""

from __future__ import annotations

from django.core.cache import cache
from django.db import models

CACHE_KEY = "moc_community:site_settings"

# Neutral defaults for a new, empty site (spec 015 US7): Admins replace them from Settings → Site.
DEFAULT_NAME_EN = "Our samaj"
DEFAULT_NAME_HI = "हमारा समाज"


class SiteSettings(models.Model):
    """One record (pk=1) holding the samaj's name, logo, cover, about text and contact."""

    name_en = models.CharField(max_length=120, default=DEFAULT_NAME_EN)
    name_hi = models.CharField(max_length=120, default=DEFAULT_NAME_HI)
    short_name = models.CharField(max_length=40, blank=True, default="")
    tagline_en = models.CharField(max_length=160, blank=True, default="")
    tagline_hi = models.CharField(max_length=160, blank=True, default="")
    logo = models.ImageField(upload_to="site/", null=True, blank=True)
    cover = models.ImageField(upload_to="site/", null=True, blank=True)
    about_en = models.TextField(blank=True, default="")
    about_hi = models.TextField(blank=True, default="")
    contact_phone = models.CharField(max_length=20, blank=True, default="")
    whatsapp = models.CharField(max_length=20, blank=True, default="")
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "site settings"
        verbose_name_plural = "site settings"

    def __str__(self) -> str:
        return self.name_en

    @property
    def is_default(self) -> bool:
        return self.name_en == DEFAULT_NAME_EN and not self.about_en and not self.logo

    def save(self, *args: object, **kwargs: object) -> None:
        self.pk = 1
        super().save(*args, **kwargs)
        cache.delete(CACHE_KEY)

    @classmethod
    def load(cls) -> SiteSettings:
        obj, _ = cls.objects.get_or_create(pk=1)
        return obj
