"""One more programme for the library of a site that is already running. A new site has it from the starter list."""

from django.db import migrations
from django.db.models import Q


def add(apps, schema_editor):
    from events.services.library import ACTIVITY_FIELDS, starter_data

    library = apps.get_model("events", "ActivityType")
    row = next((r for r in starter_data()["activities"] if r["slug"] == "garba"), None)
    if row is None:
        return
    # Somebody may have added it by hand before: then theirs stays as it is.
    there = Q(slug=row["slug"]) | Q(name__iexact=row["name"]) | Q(name_hi=row["name_hi"])
    if not library.objects.filter(there).exists():
        library.objects.create(slug=row["slug"], **{f: row[f] for f in ACTIVITY_FIELDS if f in row})


class Migration(migrations.Migration):
    dependencies = [("events", "0065_lines_for_coming_and_report")]

    operations = [migrations.RunPython(add, migrations.RunPython.noop)]
