"""Spec 012: the starter bracket templates (data; Admins copy them to make their own)."""

from django.db import migrations

ROUND_NAMES = [
    {"en": "Final", "hi": "फ़ाइनल"},
    {"en": "Semi-final", "hi": "सेमीफ़ाइनल"},
    {"en": "Quarter-final", "hi": "क्वार्टर फ़ाइनल"},
    {"en": "Round of 16", "hi": "अंतिम 16"},
    {"en": "Round of 32", "hi": "अंतिम 32"},
]

STARTERS = [
    {
        "name": "Knockout",
        "name_hi": "नॉकआउट",
        "kind": "KNOCKOUT",
        "display_order": 10,
        "structure": {"places": None, "min_entries": 2, "max_entries": 64, "third_place": False},
    },
    {
        "name": "Knockout with 3rd place match",
        "name_hi": "नॉकआउट, तीसरे स्थान के मुकाबले के साथ",
        "kind": "KNOCKOUT",
        "display_order": 20,
        "structure": {"places": None, "min_entries": 4, "max_entries": 64, "third_place": True},
    },
    {
        "name": "League (everyone plays everyone)",
        "name_hi": "लीग (सब सबसे खेलें)",
        "kind": "LEAGUE",
        "display_order": 30,
        "structure": {"places": None, "min_entries": 2, "max_entries": 20},
    },
    {
        "name": "2 groups, then semi-finals and final",
        "name_hi": "2 समूह, फिर सेमीफ़ाइनल और फ़ाइनल",
        "kind": "GROUPS_KNOCKOUT",
        "display_order": 40,
        "structure": {
            "min_entries": 6,
            "max_entries": 32,
            "groups": 2,
            "advance": 2,
            "crossover": [["A1", "B2"], ["B1", "A2"]],
            "third_place": False,
        },
    },
    {
        "name": "4 groups, then quarter-finals",
        "name_hi": "4 समूह, फिर क्वार्टर फ़ाइनल",
        "kind": "GROUPS_KNOCKOUT",
        "display_order": 50,
        "structure": {
            "min_entries": 12,
            "max_entries": 64,
            "groups": 4,
            "advance": 2,
            "crossover": [["A1", "B2"], ["C1", "D2"], ["B1", "A2"], ["D1", "C2"]],
            "third_place": False,
        },
    },
]


def add_starters(apps, schema_editor):  # noqa: ANN001, ANN201
    BracketTemplate = apps.get_model("events", "BracketTemplate")
    for starter in STARTERS:
        structure = {**starter["structure"], "round_names": ROUND_NAMES}
        BracketTemplate.objects.update_or_create(
            name=starter["name"],
            is_starter=True,
            defaults={
                "name_hi": starter["name_hi"],
                "kind": starter["kind"],
                "display_order": starter["display_order"],
                "structure": structure,
            },
        )


def remove_starters(apps, schema_editor):  # noqa: ANN001, ANN201
    apps.get_model("events", "BracketTemplate").objects.filter(is_starter=True).delete()


class Migration(migrations.Migration):
    dependencies = [("events", "0008_bracket_templates")]
    operations = [migrations.RunPython(add_starters, remove_starters)]
