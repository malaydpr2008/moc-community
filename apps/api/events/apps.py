from django.apps import AppConfig


class EventsConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "events"
    verbose_name = "Festivals, Games & Brackets"

    def ready(self) -> None:
        from events.services import current, entry_photos, push  # noqa: F401  (signal receivers)
