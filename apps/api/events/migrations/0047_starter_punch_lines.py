"""Spec 013 FR-013: the first ready lines (data; changed on the site under "Punch lines").

They praise and never mock (FR-014). The Hindi ones avoid verb forms that depend on man or woman.
"""

from django.db import migrations

LINES = {
    "WINNER": [
        ("{champion} is the {game} champion!", "{game} चैंपियन: {champion}!"),
        ("What a match! {winner} wins {score}.", "क्या मुकाबला था! {winner} की जीत, {score}।"),
        ("{village} celebrates: {winner} wins!", "{village} में खुशी: {winner} की जीत!"),
        ("Well played, {winner}!", "बहुत खूब, {winner}!"),
    ],
    "CLOSE": [
        ("So close! {winner} wins {score}.", "कड़ा मुकाबला! {winner} की जीत, {score}।"),
        ("Both sides were brilliant. {winner} wins.", "दोनों ने शानदार खेला। {winner} की जीत।"),
        ("Nobody could look away: what a {game} match!", "{game} का ऐसा मैच कि नज़र न हटे!"),
    ],
    "STAGE": [
        ("Applause for {name}!", "{name} के लिए तालियाँ!"),
        ("{name} on the stage, and all eyes are there.", "मंच पर {name}, और सबकी नज़रें वहीं।"),
        ("A beautiful moment of {game}.", "{game} का एक सुंदर पल।"),
    ],
    "MOMENT": [
        ("A moment to remember.", "याद रहने वाला पल।"),
        ("Smiles everywhere today.", "आज हर चेहरे पर मुस्कान।"),
        ("Together is more beautiful.", "साथ हो तो सब सुंदर है।"),
    ],
    "NOTICE": [
        ("Please note", "कृपया ध्यान दें"),
        ("Good to know", "जानने योग्य"),
        ("A change today", "आज एक बदलाव"),
    ],
}


def add_lines(apps, schema_editor):  # noqa: ANN001, ANN201
    PunchLine = apps.get_model("events", "PunchLine")
    for kind, lines in LINES.items():
        for order, (text, text_hi) in enumerate(lines, 1):
            PunchLine.objects.create(kind=kind, text=text, text_hi=text_hi, display_order=order)


class Migration(migrations.Migration):
    dependencies = [("events", "0046_news_from_lines")]

    operations = [migrations.RunPython(add_lines, migrations.RunPython.noop)]
