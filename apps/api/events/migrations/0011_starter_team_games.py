"""Spec 017: Cricket as a starter team game (data: change or delete it in Settings)."""

from django.db import migrations

CRICKET = {
    "name": "Cricket",
    "name_hi": "क्रिकेट",
    "playing": 11,
    "squad_max": 15,
    "display_order": 10,
    "roles": [
        {"code": "captain", "en": "Captain", "hi": "कप्तान", "one": True},
        {"code": "vice_captain", "en": "Vice-captain", "hi": "उप-कप्तान", "one": True},
        {"code": "keeper", "en": "Wicket-keeper", "hi": "विकेटकीपर", "one": False},
    ],
}


def add(apps, schema_editor):
    TeamGame = apps.get_model("events", "TeamGame")
    if not TeamGame.objects.exists():
        TeamGame.objects.create(**CRICKET)


class Migration(migrations.Migration):
    dependencies = [("events", "0010_lasting_teams")]

    operations = [migrations.RunPython(add, migrations.RunPython.noop)]
