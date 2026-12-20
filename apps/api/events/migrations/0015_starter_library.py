"""Spec 011: load the starter library and link activities and groups made before it."""

from django.db import migrations


def forward(apps, schema_editor):
    from events.services.library import link_existing, load_starter

    load_starter(
        {
            "ActivityType": apps.get_model("events", "ActivityType"),
            "Division": apps.get_model("events", "Division"),
            "EventType": apps.get_model("events", "EventType"),
        }
    )
    link_existing(
        {
            "ActivityType": apps.get_model("events", "ActivityType"),
            "Division": apps.get_model("events", "Division"),
            "ActivityModule": apps.get_model("events", "ActivityModule"),
            "EventCategory": apps.get_model("events", "EventCategory"),
        }
    )


class Migration(migrations.Migration):
    dependencies = [("events", "0014_activity_library")]

    operations = [migrations.RunPython(forward, migrations.RunPython.noop)]
