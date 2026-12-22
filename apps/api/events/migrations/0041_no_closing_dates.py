"""Digitization never closes by itself (owner, 2026-12-22): remove the closing dates already set."""

from django.db import migrations
from django.utils import timezone


def forward(apps, schema_editor):  # noqa: ANN001, ANN201
    for name in ("Festival", "ActivityModule"):
        model = apps.get_model("events", name)
        model.objects.filter(entries_close_at__isnull=False).update(
            entries_close_at=None, updated_at=timezone.now()
        )


class Migration(migrations.Migration):
    dependencies = [("events", "0040_entry_words")]

    operations = [migrations.RunPython(forward, migrations.RunPython.noop)]
