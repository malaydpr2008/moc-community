"""Site-wide settings (spec 015): the samaj describes itself here, nothing fixed in code."""

from __future__ import annotations

from django.core.cache import cache
from django.db import models

CACHE_KEY = "moc_community:site_settings"

# Spec 020: the names start empty. The web shows a neutral "Our samaj" only while both are
# empty, else the reader's language, else the other one. These were the old stored defaults.
OLD_DEFAULT_NAME_EN = "Our samaj"
OLD_DEFAULT_NAME_HI = "हमारा समाज"


class SiteSettings(models.Model):
    """One record (pk=1) holding the samaj's name, logo, cover, about text and contact."""

    name_en = models.CharField(max_length=120, blank=True, default="")
    name_hi = models.CharField(max_length=120, blank=True, default="")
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
        return self.name_en or self.name_hi or OLD_DEFAULT_NAME_EN

    @property
    def is_default(self) -> bool:
        return (
            not self.name_en
            and not self.name_hi
            and not self.about_en
            and not self.about_hi
            and not self.logo
        )

    def save(self, *args: object, **kwargs: object) -> None:
        self.pk = 1
        super().save(*args, **kwargs)
        cache.delete(CACHE_KEY)

    @classmethod
    def load(cls) -> SiteSettings:
        obj, _ = cls.objects.get_or_create(pk=1)
        return obj
