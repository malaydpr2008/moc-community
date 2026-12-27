"""Spec 080: the first ready lines of the two new kinds of news (data; changed on the site under
"Punch lines"). As those of 0047: they praise and never mock.

One of those said "Well played", which does not fit a song or a drawing. It changes only where
nobody has changed it yet."""

from django.db import migrations

LINES = {
    "COMING": [
        ("Come and cheer!", "आइए, हौसला बढ़ाइए!"),
        ("Do not miss it!", "ज़रूर देखिए!"),
        ("{game} comes next.", "अब {game} की बारी।"),
    ],
    "REPORT": [
        ("What a day!", "क्या दिन था!"),
        ("Congratulations to all winners!", "सभी विजेताओं को बधाई!"),
        ("The whole day at a glance.", "पूरा दिन एक नज़र में।"),
    ],
}


def add_lines(apps, schema_editor):  # noqa: ANN001, ANN201
    PunchLine = apps.get_model("events", "PunchLine")
    for kind, lines in LINES.items():
        for order, (text, text_hi) in enumerate(lines, 1):
            PunchLine.objects.create(kind=kind, text=text, text_hi=text_hi, display_order=order)
    PunchLine.objects.filter(text="Well played, {winner}!").update(text="Well done, {winner}!")


class Migration(migrations.Migration):
    dependencies = [("events", "0064_professional_news")]

    operations = [migrations.RunPython(add_lines, migrations.RunPython.noop)]
