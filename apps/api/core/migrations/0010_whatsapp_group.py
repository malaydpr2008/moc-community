"""Spec 053: the link of the WhatsApp group for everybody, beside that of the channel."""

from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("core", "0009_main_line")]

    operations = [
        migrations.AddField(
            model_name="sitesettings",
            name="whatsapp_group",
            field=models.CharField(blank=True, default="", max_length=200),
        ),
    ]
