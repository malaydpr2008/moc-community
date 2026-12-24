"""Nobody gives marks any more (spec 062), so the descriptions that the starter list once gave must
not say it. Only a text that is still word for word the old one is replaced, in the library and in
the events. A text that somebody changed stays."""

from django.db import migrations
from django.db.models import F
from django.utils import timezone

ON_STAGE = ("One after the other on stage.", "एक के बाद एक मंच पर।")
MADE_THERE = ("Made on the day, at the event.", "आयोजन के दिन वहीं बनाते हैं।")
OLD = [
    (
        "Judged on Sur/Pitch (10), Taal/Rhythm (10), and Expression (10).",
        "सुर (10), ताल (10) और भाव (10) पर निर्णय।",
        ON_STAGE,
    ),
    (
        "Judged on Content & Originality, Delivery, and Expression.",
        "विषय और मौलिकता, प्रस्तुति और भाव पर निर्णय।",
        ON_STAGE,
    ),
    (
        "Judged on Content & Structure, Clarity, and Stage Presence.",
        "विषय और क्रम, स्पष्टता और मंच पर आत्मविश्वास पर निर्णय।",
        ON_STAGE,
    ),
    (
        "Customizable judge rubric criteria for any cultural competition.",
        "किसी भी सांस्कृतिक प्रतियोगिता के लिए: निर्णय के मापदंड खुद तय करें।",
        ON_STAGE,
    ),
    (
        "Judged on steps, expression and presentation.",
        "ताल और कदम, भाव और प्रस्तुति पर निर्णय।",
        ON_STAGE,
    ),
    ("Judged on idea, skill and neatness.", "विचार, कौशल और सफाई पर निर्णय।", MADE_THERE),
    (
        "Judged on design, neatness and finishing on time.",
        "डिज़ाइन, सफाई और समय पर पूरा करने पर निर्णय।",
        MADE_THERE,
    ),
    ("Judged on design, colour and neatness.", "डिज़ाइन, रंग और सफाई पर निर्णय।", MADE_THERE),
]


def replace(apps, schema_editor):
    now = timezone.now()
    library = apps.get_model("events", "ActivityType").objects
    games = apps.get_model("events", "ActivityModule").objects
    for english, hindi, (new, new_hi) in OLD:
        for field, old, text in (
            ("rules_summary", english, new),
            ("rules_summary_hi", hindi, new_hi),
        ):
            library.filter(**{field: old}).update(**{field: text}, updated_at=now)
            # Phones load again only what has a newer time.
            games.filter(**{field: old}).update(
                **{field: text}, updated_at=now, version=F("version") + 1
            )


class Migration(migrations.Migration):
    dependencies = [("events", "0058_stage_programmes")]

    operations = [migrations.RunPython(replace, migrations.RunPython.noop)]
