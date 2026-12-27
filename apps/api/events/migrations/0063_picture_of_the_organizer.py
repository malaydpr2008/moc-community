"""The organization that runs an event has its own picture. The events there are keep the one their papers show today."""

from pathlib import PurePosixPath

from django.core.files.base import ContentFile
from django.db import migrations, models


def keep_the_picture(apps, schema_editor):  # noqa: ANN001, ANN201
    """Until now papers showed the site's logo beside the organizer's name. The site can get another logo after this."""
    site = apps.get_model("core", "SiteSettings").objects.first()
    if site is None or not site.logo:
        return
    named = apps.get_model("events", "Festival").objects.exclude(
        organizer_name="", organizer_name_hi=""
    )
    try:
        with site.logo.open("rb") as file:
            picture = file.read()
        for event in named:
            event.organizer_logo.save(
                PurePosixPath(site.logo.name).name, ContentFile(picture), save=False
            )
            event.save(update_fields=["organizer_logo"])
    except OSError:
        return  # The file is gone or the disk is full: the name stands alone until somebody adds a picture.


class Migration(migrations.Migration):
    dependencies = [("events", "0062_what_a_file_brought_in"), ("core", "0009_main_line")]

    operations = [
        migrations.AddField(
            model_name="festival",
            name="organizer_logo",
            field=models.ImageField(blank=True, null=True, upload_to="festivals/"),
        ),
        migrations.RunPython(keep_the_picture, migrations.RunPython.noop),
    ]
