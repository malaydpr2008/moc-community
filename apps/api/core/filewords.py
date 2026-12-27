"""Spec 076: the words people write above a column, in one place for every file the site reads.

Entries, members and games are read with the same words, so a file that one page gives out can be
read by every other page. The first two words of each field are the ones the site writes itself.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Iterable, Mapping
from typing import Any

from core.files import clean

# field → (English, Hindi, other ways people write it …)
HEADERS: dict[str, tuple[str, ...]] = {
    # --- where a person plays
    "activity": (
        "Game",
        "खेल",
        "game / activity",
        "game/activity",
        "games",
        "game name",
        "name of game",
        "name of the game",
        "activity",
        "activity name",
        "sport",
        "sports",
        "sport name",
        "name of sport",
        "name of the sport",
        "event",
        "events",
        "event name",
        "name of event",
        "name of the event",
        "competition",
        "competition name",
        "programme",
        "program",
        "खेल / कार्यक्रम",
        "खेल/कार्यक्रम",
        "खेल का नाम",
        "khel",
        "कार्यक्रम",
        "कार्यक्रम का नाम",
        "गतिविधि",
        "प्रतियोगिता",
        "प्रतियोगिता का नाम",
    ),
    "activity_hi": (
        "Game (Hindi)",
        "खेल (हिंदी)",
        "game (hi)",
        "game hi",
        "game name (hindi)",
        "game in hindi",
        "activity (hi)",
        "activity (hindi)",
    ),
    "group": (
        "Group",
        "समूह",
        "section",
        "division",
        "group name",
        "name of group",
        "समूह का नाम",
        "वर्ग",
        "वर्ग का नाम",
        "ग्रुप",
        "ग्रुप का नाम",
    ),
    "category": (
        "Category",
        "श्रेणी",
        "category name",
        "sub category",
        "subcategory",
        "उपश्रेणी",
        "श्रेणी का नाम",
        "कैटेगरी",
        "केटेगरी",
    ),
    "group_hi": (
        "Group (Hindi)",
        "समूह (हिंदी)",
        "वर्ग (हिंदी)",
        "group (hi)",
        "group hi",
        "group name (hindi)",
        "group in hindi",
        "category (hi)",
        "category (hindi)",
    ),
    "play_format": (
        "Who takes part",
        "कौन खेलता है",
        "play format",
        "format",
        "entry type",
        "type of entry",
        "type",
        "game type",
        "event type",
        "singles / doubles",
        "single / double",
        "individual / team",
        "team / individual",
        "प्रारूप",
        "खेल प्रारूप",
    ),
    "for_whom": (
        "For",
        "किसके लिए",
        "for whom",
        "gender group",
        "open to",
        "who can play",
        "who can join",
        "eligibility",
        "कौन खेल सकता है",
    ),
    "age_tier": (
        "Ages",
        "आयु वर्ग",
        "age tier",
        "age group",
        "age category",
        "tier",
        "age limit",
        "आयु श्रेणी",
        "आयु सीमा",
    ),
    "team": (
        "Team",
        "टीम",
        "team name",
        "name of team",
        "team (en)",
        "team en",
        "team name (en)",
        "टीम का नाम",
        "दल",
    ),
    "team_hi": (
        "Team (Hindi)",
        "टीम (हिंदी)",
        "team (hi)",
        "team hi",
        "team name (hi)",
        "team name (hindi)",
    ),
    # --- the person
    "full_name": (
        "Player",
        "खिलाड़ी",
        "player name",
        "player name (en)",
        "player name en",
        "player's name",
        "players name",
        "players",
        "name of player",
        "name (en)",
        "name en",
        "full name (en)",
        "english name",
        "player name english",
        "player name (english)",
        "name",
        "full name",
        "display name",
        "member name",
        "member",
        "members",
        "participant",
        "participants",
        "participant name",
        "name of participant",
        "candidate",
        "candidate name",
        "student",
        "student name",
        "name of student",
        "child",
        "child name",
        "name of child",
        "artist",
        "artist name",
        "performer",
        "performer name",
        "खिलाड़ी का नाम",
        "खिलाडी का नाम",
        "खिलाडी",
        "प्रतिभागी",
        "प्रतिभागी का नाम",
        "नाम",
        "पूरा नाम",
        "सदस्य का नाम",
        "कलाकार",
        "कलाकार का नाम",
        "छात्र का नाम",
        "बच्चे का नाम",
    ),
    "full_name_hi": (
        "Player (Hindi)",
        "खिलाड़ी (हिंदी)",
        "player (hi)",
        "player name (hi)",
        "player name hi",
        "player name (hindi)",
        "name (hi)",
        "name hi",
        "name (hindi)",
        "name in hindi",
        "full name (hi)",
        "full name (hindi)",
        "hindi name",
        "player name hindi",
        "हिंदी नाम",
    ),
    "partner": (
        "Partner",
        "जोड़ीदार",
        "partner (en)",
        "partner en",
        "partner name",
        "partner's name",
        "doubles partner",
        "requested partner",
        "जोड़ीदार का नाम",
        "पार्टनर",
    ),
    "partner_hi": (
        "Partner (Hindi)",
        "जोड़ीदार (हिंदी)",
        "partner (hi)",
        "partner hi",
    ),
    # Who entered alone wants to play with this person. A wish makes no pair.
    "wished_partner": (
        "Wished partner",
        "मनचाहा जोड़ीदार",
        "partner wish",
        "wants to play with",
        "preferred partner",
        "preferred partner name",
    ),
    # One column for both, as in the lists that the site gave out before spec 076: the other
    # person of a pair, and in a group for teams the name of the team.
    "partner_or_team": (
        "Partner / Team",
        "जोड़ीदार / टीम",
        "partner / team (en)",
        "partner / team en",
        "team / partner",
        "टीम / जोड़ीदार",
    ),
    "partner_or_team_hi": (
        "Partner / Team (Hindi)",
        "जोड़ीदार / टीम (हिंदी)",
        "partner / team (hi)",
        "partner / team hi",
    ),
    "role": (
        "Role",
        "भूमिका",
        "role in team",
        "team role",
        "position",
        "captain / vice-captain",
        "captain/vice captain",
        "c / vc",
    ),
    "captain": ("Captain", "कप्तान", "captain name", "team captain", "कप्तान का नाम"),
    "vice_captain": (
        "Vice-captain",
        "उप-कप्तान",
        "vice captain",
        "vice captain name",
        "उपकप्तान",
        "उप कप्तान",
    ),
    "village_unit": (
        "Village",
        "गाँव",
        "village / unit",
        "village/unit",
        "village / unit (en)",
        "village/unit (en)",
        "village/unit en",
        "village / unit en",
        "village (en)",
        "village en",
        "village name",
        "unit (en)",
        "unit en",
        "unit",
        "branch",
        "place",
        "town",
        "native",
        "native place",
        "native village",
        "gaon",
        "गाँव / इकाई",
        "गांव / इकाई",
        "गाँव/इकाई",
        "गांव/इकाई",
        "गांव",
        "गाँव का नाम",
        "मूल गाँव",
        "मूल गांव",
        "ग्राम",
        "इकाई",
        "स्थान",
    ),
    "village_unit_hi": (
        "Village (Hindi)",
        "गाँव (हिंदी)",
        "village / unit (hi)",
        "village/unit (hi)",
        "village/unit hi",
        "village / unit hi",
        "village (hi)",
        "village hi",
        "unit (hi)",
        "unit hi",
    ),
    # Spec 037 FR-007: the person's own permanent number.
    "person_number": (
        "Person No.",
        "व्यक्ति नंबर",
        "person no",
        "person number",
        "person id",
        "व्यक्ति नं.",
    ),
    "status": (
        "Status",
        "स्थिति",
        "entry status",
        "digitization status",
        "registration status",
        "दर्जा",
    ),
    "gender": ("Gender", "लिंग", "sex", "m / f", "m/f"),
    "age": (
        "Age",
        "आयु",
        "approx age",
        "approx. age",
        "approximate age",
        "age in years",
        "age years",
        "age yrs",
        "अनुमानित आयु",
        "उम्र",
    ),
    "date_of_birth": (
        "Date of birth",
        "जन्म तिथि",
        "dob",
        "d.o.b",
        "birth date",
        "birthdate",
        "birthday",
        "जन्म दिनांक",
        "जन्मतिथि",
    ),
    "age_dob": (
        "Age / DOB",
        "आयु / जन्म तिथि",
        "age/dob",
        "dob / age",
        "dob/age",
        "age & dob",
        "age and dob",
        "आयु / जन्मदिनांक",
        "आयु/जन्मदिनांक",
        "आयु/जन्म तिथि",
    ),
    "father_or_spouse_name": (
        "Father's / husband's name",
        "पिता / पति का नाम",
        "father's/husband's name",
        "father / husband name",
        "father/husband name",
        "father / husband",
        "father name",
        "father's name",
        "fathers name",
        "husband name",
        "husband's name",
        "guardian",
        "guardian name",
        "father / spouse",
        "father",
        "s/o",
        "d/o",
        "w/o",
        "पिता/पति का नाम",
        "पिता का नाम",
        "पति का नाम",
    ),
    "phone": (
        "Mobile No.",
        "मोबाइल नं.",
        "mobile no",
        "mobile number",
        "mobile",
        "phone",
        "phone no",
        "phone number",
        "contact",
        "contact no",
        "contact number",
        "whatsapp",
        "whatsapp no",
        "whatsapp number",
        "mob",
        "mob no",
        "mob. no",
        "ph",
        "ph no",
        "ph. no",
        "cell",
        "cell no",
        "मोबाइल नं",
        "मोबाइल नंबर",
        "मोबाइल नम्बर",
        "मोबाइल",
        "फ़ोन",
        "फोन",
        "फ़ोन नंबर",
        "फोन नंबर",
        "मो",
        "मो नं",
        "मो. नं",
        "संपर्क",
        "संपर्क नं",
        "संपर्क नंबर",
    ),
    "district": ("District", "ज़िला", "city / district", "जिला"),
    "email": ("Email", "ईमेल", "e-mail", "email address", "email id", "ई-मेल"),
    "address": ("Address", "पता"),
    "work_occupation": (
        "Occupation",
        "व्यवसाय",
        "work",
        "profession",
        "job",
        "काम",
        "काम या व्यवसाय",
        "पेशा",
    ),
    "notes": (
        "Notes",
        "टिप्पणी",
        "note",
        "remark",
        "remarks",
        "comment",
        "comments",
        "नोट",
        "नोट्स",
    ),
    # Spec 033 FR-021: the song, poem or topic of a performance.
    "performance_title": (
        "Title / Topic",
        "शीर्षक / विषय",
        "title/topic",
        "title",
        "topic",
        "performance title",
        "शीर्षक",
        "विषय",
    ),
    # Several games of one person in one cell (members' sheet).
    "entries": ("Entries", "प्रविष्टियाँ", "entry", "प्रविष्टि"),
    # --- a game and its groups
    "kind": ("Kind", "प्रकार", "kind of game", "game kind", "खेल का प्रकार"),
    "style": (
        "How results are kept",
        "नतीजा कैसे रखें",
        "result style",
        "results",
        "scoring",
        "score style",
        "नतीजे का तरीका",
    ),
    "best_of": ("Best of", "कितने में से", "sets", "best of sets", "number of sets"),
    "points_to_win": (
        "Points to win",
        "जीत के अंक",
        "points",
        "points per set",
        "points in a set",
    ),
    "overs": ("Overs", "ओवर", "overs for each side", "overs per side", "overs a side"),
    "age_from": ("Age from", "आयु से", "from age", "minimum age", "min age", "age min"),
    "age_to": ("Age up to", "आयु तक", "up to age", "maximum age", "max age", "age max"),
    "played_as": (
        "Played as",
        "कैसे खेला जाए",
        "draw",
        "draw type",
        "match format",
        "tournament format",
        "ड्रॉ",
    ),
    "places": (
        "Places",
        "कुल जगह",
        "max entries",
        "maximum entries",
        "seats",
        "limit",
        "entry limit",
        "capacity",
        "max teams",
        "maximum teams",
        "max pairs",
        "maximum pairs",
        "max participants",
        "maximum participants",
        "अधिकतम टीमें",
        "अधिकतम प्रविष्टि",
    ),
    "playing": (
        "Players in a match",
        "मैच में खिलाड़ी",
        "playing",
        "players per team",
        "team size",
        "players in a team",
    ),
    "squad_min": ("Fewest players", "कम से कम खिलाड़ी", "minimum players", "min players"),
    "squad_max": ("Most players", "ज़्यादा से ज़्यादा खिलाड़ी", "maximum players", "max players"),
    "last_date": (
        "Last date",
        "अंतिम तिथि",
        "last date for entries",
        "last date of entry",
        "last date for entry",
        "entries close",
        "closing date",
        "deadline",
    ),
    "open": ("Open for entries", "प्रविष्टि खुली", "entries open"),
    "rules": ("Rules", "नियम", "rules (en)", "rules summary"),
    "rules_hi": ("Rules (Hindi)", "नियम (हिंदी)", "rules (hi)"),
    # --- found in files the site gave out before
    "registration_id": (
        "Digitization ID",
        "प्रविष्टि आईडी",
        "registration id",
        "reg id",
        "registration uuid",
        "पंजीकरण आईडी",
    ),
    "member_id": ("Member ID", "सदस्य आईडी", "player id", "member uuid"),
    "serial_no": (
        "S.No.",
        "क्र.",
        "serial no",
        "sr no",
        "sr. no",
        "sl no",
        "sl. no",
        "s.no",
        "s. no",
        "s no",
        "sno",
        "sr",
        "sr.no",
        "sl",
        "sl.no",
        "sn",
        "s.n",
        "serial number",
        "no",
        "#",
        "क्रम संख्या",
        "क्रमांक",
        "क्रम",
        "क्रम नं",
        "क्र",
        "क्र. नं",
        "क्र. सं",
        "क्र.सं",
        "अनु. क्र",
        "अनुक्रमांक",
        "नं",
    ),
}

# How people say who somebody is, and whom a group is for.
WOMEN = (
    "women",
    "woman",
    "womens",
    "women's",
    "ladies",
    "lady",
    "ladies'",
    "female",
    "females",
    "girl",
    "girls",
    "girls'",
    "f",
    "महिला",
    "महिलाएँ",
    "महिलाएं",
    "महिलाओं",
    "स्त्री",
    "बालिका",
    "बालिकाएँ",
    "बालिकाएं",
    "बालिकाओं",
    "लड़की",
    "लड़कियाँ",
    "लड़कियां",
    "लड़कियों",
)
MEN = (
    "men",
    "man",
    "mens",
    "men's",
    "gents",
    "gent",
    "gents'",
    "male",
    "males",
    "boy",
    "boys",
    "boys'",
    "m",
    "पुरुष",
    "पुरुषों",
    "पु",
    "बालक",
    "बालकों",
    "लड़का",
    "लड़के",
    "लड़कों",
)

# A number that only says which rows belong together. It stands for the team when no column has
# the names of the teams.
LABELS = (
    "pair",
    "pair no",
    "pair number",
    "team no",
    "team number",
    "team id",
    "जोड़ी",
    "जोड़ी नं",
    "जोड़ी नंबर",
    "टीम नं",
    "टीम नंबर",
)

# Never read and never stored, whatever stands in them.
SENSITIVE: frozenset[str] = frozenset(
    (
        "aadhaar",
        "aadhaar no",
        "aadhaar number",
        "aadhaar card",
        "aadhaar id",
        "aadhar",
        "aadhar no",
        "aadhar number",
        "aadhar card",
        "aadhar id",
        "uid",
        "uid no",
        "uid number",
        "uidai",
        "आधार",
        "आधार नं.",
        "आधार नं",
        "आधार नंबर",
        "आधार नम्बर",
        "आधार संख्या",
        "आधार कार्ड",
        "pan",
        "pan id",
        "pan no",
        "pan number",
        "pan card",
        "पैन",
        "पैन नंबर",
        "पैन नम्बर",
        "पैन कार्ड",
        "passport",
        "passport no",
        "passport number",
        "पासपोर्ट",
        "पासपोर्ट नंबर",
        "पासपोर्ट नम्बर",
        "पासपोर्ट संख्या",
        "यूआईडी",
    )
)


def key(text: Any) -> str:
    """How two headers or cells are compared: no capitals, brackets, marks or double spaces."""
    value = unicodedata.normalize("NFC", str(text or "")).strip()
    if len(value) >= 2 and value[0] == "'" and value[1] in "=+-@\t\r\n":
        value = value[1:]
    value = re.sub(r"[*:()\[\]]", " ", value.lower())
    return re.sub(r"\s+", " ", value).strip()


def _header_key(text: Any) -> str:
    return re.sub(r"\s*/\s*", " / ", key(clean(text)).replace("’", "'")).rstrip(".").strip()


def alias_map(headers: Mapping[str, Iterable[str]]) -> dict[str, str]:
    return {_header_key(word): name for name, words in headers.items() for word in words}


_ALIASES = alias_map(HEADERS)
_LABELS = {_header_key(w) for w in LABELS}
_SENSITIVE = {_header_key(w) for w in SENSITIVE}
# "Player 1", "Member 2", "खिलाड़ी 3": one column for each player of a team.
_NUMBERED = re.compile(r"^(?:player|member|name|participant|खिलाड़ी|नाम|सदस्य)\s*(?:no\s*)?\d{1,2}$")


def header_field(text: Any) -> str | None:
    """`Player`, `Name / नाम`, `मोबाइल नं.*` → the field a column holds; None when it is unknown."""
    whole = _header_key(text)
    if not whole:
        return None
    if whole in _ALIASES:
        return _ALIASES[whole]
    if _NUMBERED.match(whole):
        return "player_n"
    for part in whole.split(" / "):
        if part in _ALIASES:
            return _ALIASES[part]
    return None


_NAME = {_header_key(w) for w in ("name", "names", "नाम", "नामों", "naam")}
_BESIDE_NAME = {
    _header_key(w) for w in ("of", "the", "full", "all", "s", "का", "के", "की", "ka", "ke")
}
_PEOPLE = {
    _header_key(w)
    for w in (
        "player", "participant", "contestant", "competitor", "candidate", "applicant", "student",
        "member", "athlete", "artist", "performer", "person", "people", "child", "children", "kid",
        "entrant", "pair", "couple", "जोड़ी", "जोड़ियों", "khiladi", "खिलाड़ी", "खिलाड़ियों",
        "खिलाडी", "खिलाडियों", "प्रतिभागी", "प्रतिभागियों", "सदस्य", "सदस्यों", "कलाकार",
        "कलाकारों", "छात्र", "छात्रों", "बच्चे", "बच्चों",
    )
}  # fmt: skip
_NUMBERED_TOO = re.compile(
    r"^(?:name of )?(?:player|member|name|participant|partner|खिलाड़ी|नाम|सदस्य)(?:'s)?\s*-?\s*"
    r"(?:no\.?\s*)?(?:\d{1,2}|[ab]|one|two)(?:\s*name)?$"
    r"|^(?:name of (?:the )?)?(?:1st|2nd|first|second)\s+"
    r"(?:player|member|name|participant|partner)(?:'s)?(?:\s+name)?$"
)
# Beside the words for people these say what is told about them: `Player's mobile no.`
_ABOUT_PEOPLE = (
    "full_name", "team", "village_unit", "partner", "phone", "age", "date_of_birth", "age_dob",
    "gender", "father_or_spouse_name", "captain", "vice_captain", "address", "email", "district",
    "activity",
)  # fmt: skip


def column_field(text: Any) -> str | None:
    """Like `header_field`, for a cell above a column. Nobody reads there for long, so people write
    `Names`, `Name of players`, `Teams` or `Player's village` as well. In a line of a text these
    words can be the name of a group."""
    found = header_field(text)
    if found is not None or is_label(text) or is_sensitive(text):
        return found
    whole = _header_key(text)
    if _NUMBERED_TOO.match(whole):
        return "player_n"
    # `Name & village`: such cells begin with the name.
    whole = re.split(r"\s*(?:[&,+]|\b(?:and|with)\b|\s(?:और|व)\s)", whole)[0]
    words = [w for w in re.split(r"[\s/._-]+", whole.replace("'s", "").replace("'", "")) if w]
    people = [w for w in words if _one(w) in _PEOPLE]
    rest = [w for w in words if w not in people and w not in _NAME and w not in _BESIDE_NAME]
    if not rest:
        return "full_name" if people or _NAME.intersection(words) else None
    name = _ALIASES.get(" ".join(rest)) or _ALIASES.get(" ".join(map(_one, rest)))
    if name not in _ABOUT_PEOPLE:
        return None
    return "full_name" if people and name == "team" else name  # "Team members"


def _one(word: str) -> str:
    """`players` → `player`"""
    return word[:-1] if len(word) > 3 and word.endswith("s") and not word.endswith("ss") else word


def is_sensitive(text: Any) -> bool:
    whole = _header_key(text)
    return any(part in _SENSITIVE for part in (whole, *whole.split(" / ")))


def is_label(text: Any) -> bool:
    return _header_key(text) in _LABELS


def label(name: str, lang: str = "en") -> str:
    """The header the site writes itself."""
    return HEADERS[name][1 if lang == "hi" else 0]
