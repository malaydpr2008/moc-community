"""Spec 025: idempotently sync starter category_modules and deactivate superseded blocks."""

from django.db import migrations


def forward(apps, schema_editor):
    from events.services.library import sync_starter_category_modules

    sync_starter_category_modules(
        {"CategoryModule": apps.get_model("events", "CategoryModule")},
        reactivate_current=True,
    )


class Migration(migrations.Migration):
    dependencies = [
        ("events", "0024_category_module_labels_and_registration_notes"),
    ]

    operations = [
        migrations.RunPython(forward, migrations.RunPython.noop),
    ]
