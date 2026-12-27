"""Spec 080: what a story says, in both languages, made from what the site knows about the event.

The words hold only what everybody may read: names, villages, games, places and scores. They praise
and never mock the losing side (spec 013 FR-014). They fit a woman, a man, a pair and a team alike:
no English verb that changes with the number, no Hindi verb that changes with the person. Nothing
says "today", because people read a story later too.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date
from functools import cached_property
from uuid import UUID

from django.db.models import Count, Q
from django.utils import translation
from django.utils.formats import date_format

from events.models import (
    ActivityModule,
    EventCategory,
    EventRegistration,
    Festival,
    Match,
    PerformanceEntry,
)
from events.services import entry_photos
from events.services.caps import ACTIVE_STATUSES
from events.services.event_days import day_of, day_window, event_day_number, last_day
from events.services.names import entry_name, entry_village
from events.services.winners import DONE, ENDED, KNOCKOUTS, last_ends, podiums

Two = tuple[str, str]  # English and Hindi.
Values = dict[str, Two]
Place = tuple[int, EventRegistration]

PLACES = ("winner", "champion", "name", "village", "game", "group", "score")
PLACE = re.compile(r"\{([^{}]*)\}")
FIELDS = ("heading", "heading_hi", "body", "body_hi")
HEADING_MAX, BODY_MAX = 120, 1500
NO_LABEL = "Match"  # The name of a round when nobody gave it one.


@dataclass(frozen=True)
class Words:
    heading: str
    heading_hi: str
    body: str = ""
    body_hi: str = ""


def both(pair: Two) -> Two:
    """What is missing in one language stands there in the other one."""
    return pair[0] or pair[1], pair[1] or pair[0]


# ---- What is read once ---------------------------------------------------------------------


class Known:
    """What many stories ask about the same event. Each thing is read once."""

    def __init__(self, festival: Festival) -> None:
        self.festival = festival
        self._places: dict[UUID, list[Place]] = {}

    @cached_property
    def groups(self) -> dict[UUID, set[UUID]]:
        return entry_photos.groups_with_entries(self.festival)

    def learn(self, categories: Iterable[EventCategory]) -> None:
        """The places of many groups together, instead of one group after the other."""
        new = {c.pk: c for c in categories if c.pk not in self._places}
        found = podiums(new.values()) if new else {}
        entries = EventRegistration.objects.select_related("member", "team").in_bulk(
            [UUID(p["registration_id"]) for places in found.values() for p in places]
        )
        for pk in new:
            self._places[pk] = [
                (p["rank"], entries[UUID(p["registration_id"])]) for p in found.get(pk, [])
            ]

    @cached_property
    def entries(self) -> dict[UUID, int]:
        """How many take part in each group."""
        rows = EventRegistration.objects.filter(
            category__module__festival=self.festival, status__in=ACTIVE_STATUSES
        )
        return dict(rows.order_by().values_list("category").annotate(n=Count("pk")))

    def places(self, category: EventCategory) -> list[Place]:
        self.learn([category])
        return self._places[category.pk]

    def firsts(self, category: EventCategory) -> list[EventRegistration]:
        return [entry for rank, entry in self.places(category) if rank == 1]

    def is_title(self, match: Match) -> bool:
        """The final that made the winner of the group. A league is won in many matches."""
        if match.next_match_id is not None or match.stage in ("THIRD", "GROUP"):
            return False
        if match.category.format not in KNOCKOUTS:
            return False
        return [e.pk for e in self.firsts(match.category)] == [match.winner_registration_id]

    def programme(self, category: EventCategory) -> Two:
        """The game, with the group in brackets when it has several."""
        found = entry_photos.programme(category, self.groups)
        games = both((found["game"], found["game_hi"]))
        groups = both((found["group"], found["group_hi"]))
        en, hi = (f"{g} ({part})" if part else g for g, part in zip(games, groups, strict=True))
        return en, hi


# ---- Lines -------------------------------------------------------------------------------------


def places_of(text: str) -> set[str]:
    return set(PLACE.findall(text))


def fill(text: str, values: Values, language: str) -> str | None:
    """The line with its names, or None when one of them is not known (yet)."""
    if any(not any(values.get(p, ("", ""))) for p in places_of(text)):
        return None

    def put(found: re.Match[str]) -> str:
        english, hindi = both(values[found.group(1)])
        return hindi if language == "hi" else english

    return PLACE.sub(put, text)


def game_values(module: ActivityModule) -> Values:
    return {"game": (module.name, module.name_hi)}


def group_values(category: EventCategory) -> Values:
    return game_values(category.module) | {"group": (category.name, category.name_hi)}


def score_text(match: Match) -> str:
    """The score from the winner's side, "21–15, 18–21". Only digits: right in any language."""
    payload = match.score_payload or {}
    if match.status != Match.Status.COMPLETED or not match.winner_side:
        return ""
    turned = match.winner_side == Match.Side.B
    kind = match.category.module.template_type
    if kind == ActivityModule.TemplateType.SETS_POINTS:
        pairs = [(s.get("a"), s.get("b")) for s in payload.get("sets") or [] if isinstance(s, dict)]
        if not pairs and payload.get("sets_won_a") is not None:
            pairs = [(payload["sets_won_a"], payload.get("sets_won_b"))]
    elif kind == ActivityModule.TemplateType.GENERIC_SCORE:
        pairs = [(payload.get("score_a"), payload.get("score_b"))]
    else:
        return ""
    if not pairs or any(a is None or b is None for a, b in pairs):
        return ""
    return ", ".join(f"{b}–{a}" if turned else f"{a}–{b}" for a, b in pairs)


def score_digits(match: Match) -> str:
    """As `score_text`, for each kind of game: the winner first, or side A when nobody won."""
    if match.status == Match.Status.WALKOVER:
        return ""
    payload = match.score_payload or {}
    if match.category.module.template_type == ActivityModule.TemplateType.CRICKET_INNINGS:
        first = match.winner_side or "A"
        innings = [i for i in payload.get("innings") or [] if isinstance(i, dict)]
        innings.sort(key=lambda i: i.get("side") != first)
        return " – ".join(
            f"{i.get('runs', 0)}/{i.get('wickets', 0)} ({i.get('overs', 0)})" for i in innings
        )
    if match.is_draw and payload.get("score_a") is not None:
        return f"{payload['score_a']}–{payload.get('score_b')}"
    return score_text(match)


def match_values(match: Match, known: Known) -> Values:
    winner = match.winner_registration
    values = group_values(match.category)
    if match.status not in DONE or winner is None:
        return values
    score = score_text(match)
    values |= {
        "winner": entry_name(winner),
        "village": entry_village(winner),
        "score": (score, score),
    }
    if known.is_title(match):
        values["champion"] = entry_name(winner)
    return values


def category_values(category: EventCategory, known: Known) -> Values:
    values = group_values(category)
    firsts = known.firsts(category)
    if len(firsts) == 1:
        name = entry_name(firsts[0])
        values |= {"winner": name, "champion": name, "village": entry_village(firsts[0])}
    return values


def performance_values(entry: PerformanceEntry) -> Values:
    if entry.status in (PerformanceEntry.Status.ABSENT, PerformanceEntry.Status.SCHEDULED):
        return group_values(entry.category)
    return entry_values(entry.registration, entry.category)


def entry_values(entry: EventRegistration, category: EventCategory) -> Values:
    return group_values(category) | {"name": entry_name(entry), "village": entry_village(entry)}


# ---- Headlines and texts -----------------------------------------------------------------------


def _name(entry: EventRegistration | None, label: str = "") -> Two:
    return both(entry_name(entry)) if entry is not None else (label, label)


def _from(entry: EventRegistration | None, label: str = "") -> Two:
    """ "Asha (Rampura)" """
    (en, hi), (village, village_hi) = _name(entry, label), both(entry_village(entry))
    return (f"{en} ({village})", f"{hi} ({village_hi})") if village else (en, hi)


def _headline(*choices: str) -> str:
    """The first one that fits. The last one ends after a whole word."""
    for text in choices:
        if len(text) <= HEADING_MAX:
            return text
    return choices[-1][: HEADING_MAX - 1].rsplit(" ", 1)[0] + "…"


def _heading(*choices: Two) -> Two:
    return _headline(*(c[0] for c in choices)), _headline(*(c[1] for c in choices))


def _many(names: list[Two]) -> Two:
    """ "Asha, Bela and Chitra" """
    out = []
    for words, joined in (([n[0] for n in names], " and "), ([n[1] for n in names], " और ")):
        start, last = words[:-1], words[-1:]
        out.append(joined.join([", ".join(start), *last] if start else last))
    return out[0], out[1]


def round_name(match: Match) -> Two:
    """Empty when nobody named the round."""
    label = "" if match.round_label == NO_LABEL else match.round_label
    return both((label, match.round_label_hi))


def _where(match: Match, known: Known) -> Two:
    """The game with its round: "Net game (Juniors), Final"."""
    (game, game_hi), (label, label_hi) = known.programme(match.category), round_name(match)
    return ", ".join(filter(None, (game, label))), ", ".join(filter(None, (game_hi, label_hi)))


def _sides(match: Match) -> tuple[Two, Two, Two, Two]:
    """Winner and loser, each as a name and with the village."""
    a = (match.side_a_registration, match.side_a_label)
    b = (match.side_b_registration, match.side_b_label)
    winner, loser = (b, a) if match.winner_side == Match.Side.B else (a, b)
    if match.winner_registration_id and winner[0] is None:
        winner = (match.winner_registration, winner[1])
    return _name(*winner), _name(*loser), _from(*winner), _from(*loser)


_BY = re.compile(r"won by (\d+) (wicket|run)")


def _innings(match: Match) -> tuple[Two, Two]:
    """How far the winner was ahead, and what each side made. Empty for all other games."""
    payload = match.score_payload or {}
    rows = [i for i in payload.get("innings") or [] if isinstance(i, dict)]
    if match.category.module.template_type != ActivityModule.TemplateType.CRICKET_INNINGS:
        return ("", ""), ("", "")
    margin = ("", "")
    if by := _BY.search(str(payload.get("result_text") or "")):
        count, what = by.groups()
        word = what if count == "1" else f"{what}s"
        margin = f" by {count} {word}", f"{count} {'रन' if what == 'run' else 'विकेट'} से "
    a = _name(match.side_a_registration, match.side_a_label)
    b = _name(match.side_b_registration, match.side_b_label)
    made, made_hi = [], []
    for inn in sorted(rows, key=lambda i: i.get("side") != match.winner_side):
        name, name_hi = b if inn.get("side") == Match.Side.B else a
        total = f"{inn.get('runs', 0)}/{inn.get('wickets', 0)}"
        overs = inn.get("overs") or 0
        made.append(f"{name}: {total} in {overs} overs.")
        made_hi.append(f"{name_hi}: {overs} ओवर में {total}।")
    return margin, (" ".join(made), " ".join(made_hi))


def _after(match: Match, known: Known) -> Two:
    """What the win means: the third places after a final, or the next round."""
    if known.is_title(match):
        thirds = [_from(entry) for rank, entry in known.places(match.category) if rank == 3]
        if not thirds:
            return "", ""
        en, hi = _many(thirds)
        return f"Third place: {en}.", f"तीसरा स्थान: {hi}।"
    following = match.next_match
    if following is None:
        return "", ""
    label, label_hi = round_name(following)
    if not label:
        return "", ""
    ours = match.winner_registration_id
    sides = (following.side_a_registration, following.side_b_registration)
    others = [s for s in sides if s is not None and s.pk != ours]
    if others:
        name, name_hi = _name(others[0])
        return f"Next round: {label}, against {name}.", f"अगला राउंड: {label_hi}, सामने {name_hi}।"
    return f"Next round: {label}.", f"अगला राउंड: {label_hi}।"


def _is_last_step(match: Match) -> bool:
    """The winner is in the final now."""
    following = match.next_match
    return following is not None and following.next_match_id is None and following.stage != "THIRD"


def match_words(match: Match, known: Known, *, close: bool = False) -> Words | None:
    """None when nobody has won."""
    if match.status not in DONE or match.winner_registration_id is None:
        return None
    (winner, winner_hi), (loser, loser_hi), one, other = _sides(match)
    game, game_hi = known.programme(match.category)
    short, short_hi = both((match.category.module.name, match.category.module.name_hi))
    plain = (f"{winner} beat {loser}", f"{winner_hi} ने {loser_hi} को हराया")
    if not loser:
        plain = (f"{winner} won", f"{winner_hi} की जीत")
    last = (f"{winner} won", f"{winner_hi} की जीत")
    if known.is_title(match):
        choices = [
            (f"The {g} title goes to {winner}", f"{g_hi} का खिताब {winner_hi} के नाम")
            for g, g_hi in ((game, game_hi), (short, short_hi))
        ]
    elif match.stage == "THIRD":
        choices = [
            (f"Third place in {g} goes to {winner}", f"{g_hi} में तीसरा स्थान {winner_hi} के नाम")
            for g, g_hi in ((game, game_hi), (short, short_hi))
        ]
    elif close:
        choices = [
            (f"{winner} beat {loser} in a close match", f"कड़े मुकाबले में {winner_hi} की जीत"),
            (f"A close match: {winner} won", f"कड़े मुकाबले में {winner_hi} की जीत"),
        ]
    elif _is_last_step(match):
        choices = [
            (f"{winner} in the {g} final", f"{g_hi} के फ़ाइनल में {winner_hi}")
            for g, g_hi in ((game, game_hi), (short, short_hi))
        ]
    else:
        choices = [plain]
    heading, heading_hi = _heading(*choices, last)

    where, where_hi = _where(match, known)
    margin, made = _innings(match)
    if match.status == Match.Status.WALKOVER:
        first = (
            f"{where}: the match was not played to the end. The win goes to {one[0]}.",
            f"{where_hi}: मैच पूरा नहीं खेला गया। जीत {one[1]} के नाम।",
        )
    elif not loser:
        first = f"{where}: {one[0]} won.", f"{where_hi}: {one[1]} की जीत।"
    else:
        score = score_text(match)
        first = (
            f"{where}: {one[0]} beat {other[0]}{f' {score}' if score else margin[0]}.",
            f"{where_hi}: {one[1]} ने {other[1]} को {f'{score} से ' if score else margin[1]}हराया।",
        )
    after = _after(match, known)
    body, body_hi = (" ".join(filter(None, (first[i], made[i], after[i]))) for i in (0, 1))
    return Words(heading, heading_hi, body[:BODY_MAX], body_hi[:BODY_MAX])


_RANKS: dict[int, Two] = {
    1: ("first place", "पहला स्थान"),
    2: ("second place", "दूसरा स्थान"),
    3: ("third place", "तीसरा स्थान"),
}


def category_words(category: EventCategory, known: Known) -> Words | None:
    """The winners of a group that has no final: a programme, a race, a league."""
    places = known.places(category)
    firsts = [_name(entry) for rank, entry in places if rank == 1]
    if not firsts:
        return None
    game, game_hi = known.programme(category)
    short, short_hi = both((category.module.name, category.module.name_hi))
    names, names_hi = _many(firsts)
    choices = [
        (f"First place in {g} goes to {n}", f"{g_hi} में पहला स्थान {n_hi} के नाम")
        for g, g_hi, n, n_hi in (
            (game, game_hi, names, names_hi),
            (short, short_hi, names, names_hi),
            (short, short_hi, *firsts[0]),
        )
    ]
    heading, heading_hi = _heading(*choices)
    rows, rows_hi = [], []
    for rank, (word, word_hi) in _RANKS.items():
        if of_rank := [_from(entry) for r, entry in places if r == rank]:
            en, hi = _many(of_rank)
            rows.append(f"{word} {en}")
            rows_hi.append(f"{word_hi} {hi}")
    body = f"Winners of {game}: {', '.join(rows)}."
    body_hi = f"{game_hi} के विजेता: {', '.join(rows_hi)}।"
    return Words(heading, heading_hi, body[:BODY_MAX], body_hi[:BODY_MAX])


def entry_words(entry: EventRegistration, category: EventCategory, known: Known) -> Words:
    """Somebody who takes part, for a nice moment. What happened only the writer knows."""
    game, game_hi = known.programme(category)
    short, short_hi = both((category.module.name, category.module.name_hi))
    name, name_hi = _name(entry)
    heading, heading_hi = _heading(
        (f"{name} in {game}", f"{game_hi} में {name_hi}"),
        (f"{name} in {short}", f"{short_hi} में {name_hi}"),
        (name, name_hi),
    )
    return Words(heading, heading_hi)


def performance_words(entry: PerformanceEntry, known: Known) -> Words | None:
    Status = PerformanceEntry.Status
    if entry.status not in (Status.PERFORMING, Status.COMPLETED):
        return None
    words = entry_words(entry.registration, entry.category, known)
    game, game_hi = known.programme(entry.category)
    who, who_hi = _from(entry.registration)
    title = entry.title_or_topic.strip()
    body = f"{who} took part in {game}{f' with “{title}”' if title else ''}."
    body_hi = f"{game_hi} में {who_hi} की प्रस्तुति{f': “{title}”' if title else ''}।"
    return Words(words.heading, words.heading_hi, body[:BODY_MAX], body_hi[:BODY_MAX])


def game_words(module: ActivityModule) -> Words:
    game, game_hi = both((module.name, module.name_hi))
    return Words(*_heading((f"A moment from {game}", f"{game_hi} का एक पल")))


def coming_match_words(match: Match, known: Known) -> Words | None:
    """None once it has begun, and while a side is not known. The time is not in the words: it can
    change, and the page shows the one that holds."""
    a, b = match.side_a_registration, match.side_b_registration
    if match.status != Match.Status.SCHEDULED or a is None or b is None:
        return None
    (one, one_hi), (two, two_hi) = _name(a), _name(b)
    where, where_hi = _where(match, known)
    game, game_hi = known.programme(match.category)
    heading, heading_hi = _heading(
        (f"{where}: {one} against {two}", f"{where_hi}: {one_hi} बनाम {two_hi}"),
        (f"{one} against {two}", f"{one_hi} बनाम {two_hi}"),
        (f"Coming up: {game}", f"जल्द ही: {game_hi}"),
    )
    (from_a, from_a_hi), (from_b, from_b_hi) = _from(a), _from(b)
    body = f"{from_a} and {from_b} play against each other."
    body_hi = f"मुकाबला {from_a_hi} और {from_b_hi} के बीच।"
    return Words(heading, heading_hi, body, body_hi)


def is_over(category: EventCategory) -> bool:
    return category.stage_over_at is not None or category.winners_published


def coming_group_words(category: EventCategory, known: Known) -> Words | None:
    """A programme that has not begun."""
    if category.stage_started_at is not None or is_over(category):
        return None
    game, game_hi = known.programme(category)
    heading, heading_hi = _heading((f"Coming up: {game}", f"जल्द ही: {game_hi}"))
    count = known.entries.get(category.pk)
    if not count:
        return Words(heading, heading_hi)
    return Words(heading, heading_hi, f"Participants: {count}.", f"प्रतिभागी: {count}।")


# ---- A whole day -------------------------------------------------------------------------------


def day_name(festival: Festival, day: date) -> Two:
    """ "Day 2". Games before or after the event, and an event of one day, have the date."""
    first, last = festival.start_date, last_day(festival)
    if first and last and first < last and first <= day <= last:
        number = event_day_number(festival, day)
        return f"Day {number}", f"दिन {number}"
    names = []
    for language in ("en", "hi"):
        with translation.override(language):
            names.append(date_format(day, "j F"))
    return names[0], names[1]


@dataclass(frozen=True)
class DayFacts:
    results: int
    groups: list[EventCategory]  # Those that got their winners on this day, the last one first.


def day_facts(festival: Festival, day: date, known: Known) -> DayFacts:
    begin, end = day_window(day)
    results = (
        Match.objects.filter(category__module__festival=festival, status__in=DONE)
        .exclude(score_payload__has_key="bye")
        .annotate(over_at=ENDED)
        .filter(over_at__gte=begin, over_at__lt=end)
        .count()
    )
    ends = last_ends(festival)
    posted = Q(winners_published=True, winners_published_at__gte=begin)
    played = [pk for pk, at in ends.items() if begin <= at < end]
    categories = EventCategory.objects.filter(module__festival=festival)
    found = []
    for category in categories.filter(posted | Q(pk__in=played)).select_related("module"):
        at = category.winners_published_at or ends.get(category.pk)
        if at is not None and begin <= at < end:
            found.append((at, category))
    known.learn(category for _, category in found)
    found.sort(key=lambda row: (row[0], str(row[1].pk)), reverse=True)
    return DayFacts(results, [c for _, c in found if known.firsts(c)])


def day_words(festival: Festival, day: date, known: Known) -> Words | None:
    """None for a day without a result."""
    facts = day_facts(festival, day, known)
    if not facts.results and not facts.groups:
        return None
    name, name_hi = day_name(festival, day)
    heading, heading_hi = f"{name}: all winners", f"{name_hi}: सभी विजेता"
    if not facts.groups:
        heading, heading_hi = f"{name} in short", f"{name_hi}: एक नज़र में"
    rows, rows_hi = [], []
    if facts.results:
        rows.append(f"Matches decided: {facts.results}.")
        rows_hi.append(f"मैचों के परिणाम: {facts.results}।")
    for category in facts.groups:
        (game, game_hi) = known.programme(category)
        names, names_hi = _many([_name(entry) for entry in known.firsts(category)])
        rows.append(f"{game}: {names}")
        rows_hi.append(f"{game_hi}: {names_hi}")
    return Words(heading, heading_hi, _rows(rows), _rows(rows_hi))


def _rows(rows: list[str]) -> str:
    """As many whole lines as fit. The page shows all of them below."""
    text = ""
    for row in rows:
        longer = f"{text}\n{row}" if text else row
        if len(longer) > BODY_MAX:
            break
        text = longer
    return text


def newest_days(festival: Festival, limit: int) -> list[date]:
    """The last days on which a match ended or winners were posted."""
    ends = [at for at in last_ends(festival).values()]
    ends += EventCategory.objects.filter(
        module__festival=festival, winners_published_at__isnull=False
    ).values_list("winners_published_at", flat=True)
    return sorted({day_of(at) for at in ends}, reverse=True)[:limit]
