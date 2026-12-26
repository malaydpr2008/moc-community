"""Spec 076: the fields that the columns of a table and the words of a list can stand for."""

from __future__ import annotations

# What one table column or one "Word: value" line can say about a game and about a group.
GAME_FIELDS = (
    "kind",
    "style",
    "best_of",
    "points_to_win",
    "overs",
    "last_date",
    "rules",
    "rules_hi",
)
GROUP_FIELDS = (
    "play_format",
    "for_whom",
    "age_tier",
    "age_from",
    "age_to",
    "played_as",
    "places",
    "playing",
    "squad_min",
    "squad_max",
    "open",
)
HINTS = ("play_format", "for_whom", "age_tier")
# Beside a game or a group, and not beside a person, these columns and words say who it is for.
OF_A_GROUP = {
    "gender": "for_whom",
    "age": "age_tier",
    "age_dob": "age_tier",
    "entries": "play_format",
}
# Nobody writes these about people.
SURELY_GAMES = (
    "kind",
    "overs",
    "played_as",
    "rules",
    "rules_hi",
    "squad_min",
    "squad_max",
    "last_date",
)
WHO = (*HINTS, "age_from", "age_to")
PLACE = ("activity", "activity_hi", "group", "group_hi", "category", "team", "team_hi", *HINTS)
IN_ORDER = ("activity", "category", "group", *HINTS, "team")
NAMES = ("full_name", "full_name_hi", "player_n")
PARTNER = ("partner", "partner_or_team")
# One of these words says that a line holds the names of the columns, whatever stands beside it.
ENOUGH = (*NAMES, "team")
PERSONAL = (
    "phone",
    "email",
    "age",
    "date_of_birth",
    "age_dob",
    "gender",
    "father_or_spouse_name",
    "district",
    "person_number",
    "member_id",
)
# What a line can say about the entry of a whole team.
OF_THE_ENTRY = ("status", "notes", "performance_title")
# Which place a field names.
KIND_OF = {"activity": "game", "group": "group", "category": "group", "team": "team"}
