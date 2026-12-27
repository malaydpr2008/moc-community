"""Site-wide settings (spec 015): the samaj describes itself here, nothing fixed in code."""

from __future__ import annotations

from django.core.cache import cache
from django.db import models

CACHE_KEY = "moc_community:site_settings"

# Spec 020: the names start empty. The web shows a neutral "Our samaj" only while both are
# empty, else the reader's language, else the other one. These were the old stored defaults.
OLD_DEFAULT_NAME_EN = "Our samaj"
OLD_DEFAULT_NAME_HI = "हमारा समाज"

# Spec 036 (ADR 0006): the first texts; an Admin can change them on the site. The main line is
# about media, and the purpose says that this is a platform for simulation and management.
PLATFORM_LINE_EN = "Media and Broadcasting"
PLATFORM_LINE_HI = "मीडिया एवं प्रसारण"
PURPOSE_EN = (
    "We show our community events to everybody: news, photos, live scores and results. This is "
    "also a digital simulation and management platform for these events. We keep the entries, "
    "draws, schedules, scores and results in one place, so that every event runs smoothly. The "
    "platform does not decide anything about an event. That is up to the event organizer."
)
PURPOSE_HI = (
    "हम अपने सामुदायिक आयोजन सब तक पहुँचाते हैं: समाचार, फ़ोटो, लाइव स्कोर और परिणाम। यह इन "
    "आयोजनों का डिजिटल सिमुलेशन एवं प्रबंधन मंच भी है। हम प्रविष्टियाँ, ड्रॉ, समय-सारणी, स्कोर और "
    "परिणाम एक ही जगह रखते हैं, ताकि हर आयोजन सुचारु रूप से चले। यह मंच आयोजन से जुड़ा कोई निर्णय "
    "नहीं करता। वे निर्णय आयोजक करते हैं।"
)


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
    # Spec 036: what this platform is, apart from the community and from any event organizer.
    platform_line_en = models.CharField(max_length=120, blank=True, default=PLATFORM_LINE_EN)
    platform_line_hi = models.CharField(max_length=120, blank=True, default=PLATFORM_LINE_HI)
    purpose_en = models.TextField(blank=True, default=PURPOSE_EN)
    purpose_hi = models.TextField(blank=True, default=PURPOSE_HI)
    contact_phone = models.CharField(max_length=20, blank=True, default="")
    whatsapp = models.CharField(max_length=20, blank=True, default="")
    # Spec 053: both are public. The volunteers' group is on Festival and private, unless it is
    # this same one (ADR 0031).
    whatsapp_channel = models.CharField(max_length=200, blank=True, default="")
    whatsapp_group = models.CharField(max_length=200, blank=True, default="")
    # Spec 075: on event days the front page is the coverage. Off: the front page from before.
    coverage_front_page = models.BooleanField(default=True)
    # Also before and after the event days. A field of its own, so that a page of an older version
    # still reads and changes the first one as before.
    coverage_always = models.BooleanField(default=False)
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


class HistoryEntry(models.Model):
    """Spec 010 FR-008: who changed what and when. Private details show "changed", never values."""

    actor = models.ForeignKey(
        "accounts.MemberProfile",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="history_entries",
    )
    actor_name = models.CharField(max_length=150, blank=True, default="")
    action = models.CharField(max_length=40)
    target_type = models.CharField(max_length=40)
    target_id = models.CharField(max_length=64, blank=True, default="")
    target_label = models.CharField(max_length=200, blank=True, default="")
    changes = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["target_type", "target_id"])]
