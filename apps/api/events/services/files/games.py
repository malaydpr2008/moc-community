"""Spec 076: games and groups from a file, made or changed by the rules of their own page."""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from typing import Any

from django.core.exceptions import ValidationError

from accounts.models import community_day_end
from core.files import clean, in_lines
from events.models import (
    ActivityModule,
    CategoryModule,
    EventCategory,
    EventRegistration,
    Match,
    PerformanceEntry,
)
from events.services.category_modules import (
    build_signature,
    combine_names,
    default_bracket_format,
    default_entry_type,
)
from events.services.event_days import day_of
from events.services.files import words
from events.services.files.finding import Here, facts_of_group, limits_of, same_entry
from events.services.files.undo import plain
from events.services.files.words import Entry, Facts, Kind, Style, tidy_name
from events.services.library import find_activity, module_values
from events.services.templates import normalize_template_config

CONFIG = {"best_of": "best_of", "points_to_win": "points_to_win", "overs": "overs_per_side"}
# The numbers that a way of counting knows; all others do not belong to it.
COUNTED_WITH = {
    Style.SETS_POINTS: ("best_of", "points_to_win"),
    Style.CRICKET_INNINGS: ("overs",),
}
SIZES = ("playing", "squad_min", "squad_max")
LONGEST_RULES = 30_000  # as much as a cell of Excel holds
OLDEST = 120
SETTINGS = (
    "kind",
    "style",
    *CONFIG,
    "last_date",
    "rules",
    "rules_hi",
    "played_as",
    "places",
    "playing",
    "squad_min",
    "squad_max",
    "open",
)
BRACKETS = {
    EventCategory.Format.KNOCKOUT,
    EventCategory.Format.ROUND_ROBIN,
    EventCategory.Format.GROUPS_KNOCKOUT,
}


@dataclass
class Change:
    what: str
    was: str
    will: str

    def as_dict(self) -> dict[str, str]:
        return {"what": self.what, "was": self.was, "will": self.will}


@dataclass
class Made:
    """What the file does to one game or group."""

    status: str  # new | changed | same
    changes: list[Change] = field(default_factory=list)
    # Words that were not understood, and changes that are not possible any more.
    notes: list[dict[str, str]] = field(default_factory=list)
    # The fields as they were, for taking an upload back.
    before: dict[str, Any] = field(default_factory=dict)

    def and_then(self, more: Made) -> None:
        """The same game under a second name in the file."""
        self.changes += more.changes
        self.notes += [n for n in more.notes if n not in self.notes]
        self.before = {**more.before, **self.before}
        if self.status == "same":
            self.status = more.status


def _shown(what: str, value: Any, lang: str) -> str:
    if value is None or value == "":
        return ""
    tables = {
        "kind": words.KIND,
        "style": words.STYLE,
        "played_as": words.PLAYED,
        "play_format": words.ENTRY,
        "for_whom": words.FOR,
    }
    if what in tables:
        return words.said(tables[what], value, lang)
    if isinstance(value, bool):
        return (words.YES if value else words.NO)[1 if lang == "hi" else 0]
    if what == "last_date":
        return f"{day_of(value):%d-%m-%Y}"
    return clean(value)[:120]


# --- What a file says ---------------------------------------------------------------------------


@dataclass
class Wanted:
    values: dict[str, Any] = field(default_factory=dict)
    notes: list[dict[str, str]] = field(default_factory=list)
    # "Age from" and "Age up to", when the file has them in places of their own.
    ages: list[str] = field(default_factory=list)


def _bad(out: Wanted | Made, what: str, value: Any) -> None:
    out.notes.append({"code": "not_understood", "what": what, "value": clean(value)[:60]})


def _never(made: Made, what: str) -> None:
    """Understood, but this game or group has no such setting."""
    made.notes.append({"code": "not_possible", "what": what, "value": ""})


def wanted_game(raw: dict[str, Any]) -> Wanted:
    out = Wanted()
    for what, read in (("kind", words.kind_of), ("style", words.style_of)):
        if clean(raw.get(what)):
            found = read(raw[what])
            if found is None:
                _bad(out, what, raw[what])
            else:
                out.values[what] = found
    for what in CONFIG:
        if clean(raw.get(what)):
            found = words.number(raw[what])
            if found is None:
                _bad(out, what, raw[what])
            else:
                out.values[what] = found
    if clean(raw.get("last_date")):
        last = words.day(raw["last_date"])
        if last is None:
            _bad(out, "last_date", raw["last_date"])
        else:
            out.values["last_date"] = community_day_end(last)
    for what in ("rules", "rules_hi"):
        if clean(raw.get(what)):
            text = in_lines(raw[what])
            if len(text) > LONGEST_RULES:
                _bad(out, what, text)
            else:
                out.values[what] = text
    if tidy_name(raw.get("activity_hi")):
        out.values["name_hi"] = tidy_name(raw["activity_hi"])[:120]
    return out


def wanted_group(here: Here, name: str, raw: dict[str, Any]) -> tuple[Wanted, Facts]:
    out = Wanted()
    facts = facts_of_group(here, name, raw)
    if clean(raw.get("play_format")) and words.entry_of(raw["play_format"]) is None:
        # "Played as" and "Who takes part" are both called a format by many people.
        played = words.played_of(raw["play_format"])
        said = here.facts(raw["play_format"])
        if played is not None:
            raw = {**raw, "played_as": raw.get("played_as") or raw["play_format"]}
        elif said.rest or said.entry is None:
            _bad(out, "play_format", raw["play_format"])
    for what in ("for_whom", "age_tier"):
        if clean(raw.get(what)) and here.facts(raw[what]).rest:
            _bad(out, what, raw[what])
    if clean(raw.get("played_as")):
        played = words.played_of(raw["played_as"])
        if played is None:
            _bad(out, "played_as", raw["played_as"])
        else:
            out.values["played_as"] = played
    for what in ("places", "playing", "squad_min", "squad_max"):
        if clean(raw.get(what)):
            found = words.number(raw[what])
            if found is None or not found:
                _bad(out, what, raw[what])
            else:
                out.values[what] = found
    if clean(raw.get("open")):
        found = words.yes_no(raw["open"])
        if found is None:
            _bad(out, "open", raw["open"])
        else:
            out.values["open"] = found
    if tidy_name(raw.get("group_hi")):
        out.values["name_hi"] = tidy_name(raw["group_hi"])[:120]
    for what in ("age_from", "age_to"):
        if clean(raw.get(what)):
            years = words.number(raw[what])
            if years is None or years > OLDEST:
                _bad(out, what, raw[what])
            else:
                out.ages.append(what)
    if len(out.ages) == 2 and not _in_order(facts.ages):
        _bad(out, "age_from", f"{raw['age_from']} – {raw['age_to']}")
        out.ages = []
    if not _in_order(facts.ages):
        facts = replace(facts, ages=None)
    return out, facts


def _in_order(ages: tuple[int | None, int | None] | None) -> bool:
    """Somebody can be as old as this."""
    low, high = ages or (None, None)
    return max(low or 0, high or 0) <= OLDEST and (low is None or high is None or low <= high)


def _fitting(values: dict[str, Any], group: Any, made: Made) -> dict[str, Any]:
    """The settings that this group can have. The others are named, not dropped."""
    out = dict(values)
    size = {Entry.SOLO: 1, Entry.DOUBLES: 2}.get(out.get("play_format", group.entry_type))
    for what in SIZES if size else ():
        if out.pop(what, size) != size:  # One player in singles is no news.
            _never(made, what)
    if group.module.kind == Kind.FUN and out.pop("places", None) is not None:
        _never(made, "places")  # A fun game has room for everybody.
    most = out.get("squad_max", group.squad_max)
    for what in ("playing", "squad_min"):
        least = out.get(what, getattr(group, what))
        if not (least and most and least > most):
            continue
        # More players in a match than in the whole team: the number of the file does not count.
        wrong = "squad_max" if "squad_max" in out else what
        if wrong in out:
            _bad(made, wrong, out.pop(wrong))
        most = out.get("squad_max", group.squad_max)
    return out


# --- Making and changing --------------------------------------------------------------------------


def _config(style: str, base: dict[str, Any] | None, values: dict[str, Any]) -> dict[str, Any]:
    config = dict(base or {})
    for what in COUNTED_WITH.get(style, ()):
        if what in values:
            config[CONFIG[what]] = values[what]
    return normalize_template_config(style, config)


def make_game(here: Here, name: str, want: Wanted) -> tuple[ActivityModule, Made]:
    """A game that is not in the event yet. The library gives what the file leaves out."""
    values = want.values
    base = here.library_named(name)
    if base is None:
        cultural = values.get("kind") == Kind.CULTURAL or values.get("style") == Style.JUDGE_RUBRIC
        base = find_activity("custom-cultural" if cultural else "generic")
        copied = module_values(base) if base else {}
        copied.update(name=name, name_hi="", rules_summary="", rules_summary_hi="")
        linked = None
    else:
        copied, linked = module_values(base), base
    style = values.get("style") or copied.get("template_type") or Style.GENERIC_SCORE
    same_style = style == copied.get("template_type")
    made = Made("new", notes=list(want.notes))
    try:
        config = _config(style, copied.get("template_config") if same_style else None, values)
    except (ValidationError, ValueError, TypeError):
        for what in COUNTED_WITH.get(style, ()):
            if what in values:
                _never(made, what)
        config = _config(style, None, {})
    for what in CONFIG:
        if what in values and what not in COUNTED_WITH.get(style, ()):
            _never(made, what)
    game = ActivityModule.objects.create(
        festival=here.festival,
        name=(copied.get("name") or name)[:120],
        name_hi=values.get("name_hi") or copied.get("name_hi", ""),
        kind=values.get("kind") or copied.get("kind") or Kind.GAME,
        template_type=style,
        template_config=config,
        rules_summary=values.get("rules", copied.get("rules_summary", "")),
        rules_summary_hi=values.get("rules_hi", copied.get("rules_summary_hi", "")),
        entries_close_at=values.get("last_date"),
        activity_type=linked,
        display_order=max((g.display_order for g in here.games), default=0) + 10,
    )
    here.add_game(game)
    return game, made


def _used(game: ActivityModule) -> bool:
    """Something was played: how results are kept can't change any more."""
    return (
        Match.objects.filter(category__module=game)
        .exclude(status__in=[Match.Status.SCHEDULED, Match.Status.CANCELLED])
        .exists()
        or PerformanceEntry.objects.filter(category__module=game).exists()
    )


_GAME_BACK = (
    "name_hi",
    "kind",
    "template_type",
    "template_config",
    "rules_summary",
    "rules_summary_hi",
    "entries_close_at",
)
_GROUP_BACK = (
    "name_hi",
    "format",
    "max_participants",
    "playing",
    "squad_min",
    "squad_max",
    "registration_open",
    "entry_type",
    "gender_filter",
    "age_min",
    "age_max",
    "module_signature",
)


def changed_fields(row: Any, was: dict[str, Any]) -> dict[str, Any]:
    return {f: plain(v) for f, v in was.items() if getattr(row, f) != v}


def change_game(game: ActivityModule, want: Wanted, lang: str) -> Made:
    """Only what the file says is changed; an empty place in it changes nothing."""
    values, made = want.values, Made("same", notes=list(want.notes))
    config = game.template_config or {}
    was = {f: getattr(game, f) for f in _GAME_BACK}
    now = {
        "name_hi": game.name_hi,
        "kind": game.kind,
        "style": game.template_type,
        "rules": game.rules_summary,
        "rules_hi": game.rules_summary_hi,
        "last_date": game.entries_close_at,
        **{what: config.get(k) for what, k in CONFIG.items()},
    }
    style = values.get("style", game.template_type)
    asked = {w: v for w, v in values.items() if v != now.get(w)}
    for what in ("rules", "rules_hi"):
        # The empty lines and spaces between the words are not a change.
        if what in asked and asked[what].split() == str(now[what] or "").split():
            asked.pop(what)
    last = game.entries_close_at
    if last and "last_date" in asked and day_of(last) == day_of(asked["last_date"]):
        asked.pop("last_date")  # The page knows the hour, a file only the day.
    for what in CONFIG:
        if what in asked and what not in COUNTED_WITH.get(style, ()):
            _never(made, what)
            asked.pop(what)
    scoring = {"style", *CONFIG} & set(asked)
    if scoring and _used(game):
        for what in sorted(scoring):
            made.notes.append({"code": "already_played", "what": what, "value": ""})
            asked.pop(what)
    if {"style", *CONFIG} & set(asked):
        base = config if style == game.template_type else None
        try:
            game.template_config = _config(style, base, asked)
            game.template_type = style
        except (ValidationError, ValueError, TypeError):
            for what in sorted({"style", *CONFIG} & set(asked)):
                _never(made, what)
                asked.pop(what)
    if not asked:
        return made
    fields = {
        "name_hi": "name_hi",
        "kind": "kind",
        "rules": "rules_summary",
        "rules_hi": "rules_summary_hi",
        "last_date": "entries_close_at",
    }
    for what, value in asked.items():
        made.changes.append(Change(what, _shown(what, now[what], lang), _shown(what, value, lang)))
        if what in fields:
            setattr(game, fields[what], value)
    made.status = "changed"
    made.before = changed_fields(game, was)
    game.version += 1
    game.save()
    return made


def _blocks(here: Here, entry: str, gender: str, ages: tuple[Any, Any]) -> list[CategoryModule]:
    """The building blocks that say exactly this, or none at all."""
    dim = CategoryModule.Dimension
    entry_block = next(
        (b for b in here.blocks if b.dimension == dim.FORMAT and b.entry_type == entry), None
    )
    who = next(
        (b for b in here.blocks if b.dimension == dim.GROUP and (b.gender or "") == gender), None
    )
    age = next(
        (b for b in here.blocks if b.dimension == dim.AGE_TIER and (b.age_min, b.age_max) == ages),
        None,
    )
    return [entry_block, who, age] if entry_block and who and age else []


def _by_size(values: dict[str, Any]) -> str | None:
    """Eleven players in a match are a team, also when nothing else says so. "Most players" alone
    can be the places for all."""
    least = values.get("playing") or values.get("squad_min")
    if not least:
        return None
    alone = values.get("squad_max", least) == least
    return {1: Entry.SOLO, 2: Entry.DOUBLES}.get(least, Entry.TEAM) if alone else Entry.TEAM


def make_group(
    here: Here,
    game: ActivityModule,
    name: str,
    want: Wanted,
    facts: Facts,
    *,
    entry: str | None = None,
    spoken: str = "",
) -> tuple[EventCategory, Made]:
    """``entry``: what the lines below look like, ``spoken``: the words beside a group without a
    name. Both count only when nothing better is said."""
    kind = facts.entry or entry or _by_size(want.values) or default_entry_type(game)
    gender, ages = facts.gender or "", facts.ages or (None, None)
    # "Junior boys" is not the group of all boys: a word nobody here knows makes it a group apart.
    blocks = [] if facts.rest else _blocks(here, kind, gender, ages)
    signature = build_signature(*blocks) if blocks else ""
    if signature and any(g.module_signature == signature for g in here.groups[game.pk]):
        blocks, signature = [], ""
    auto = combine_names(*blocks) if blocks else ("", "")
    label = tidy_name(name) or auto[0] or tidy_name(spoken) or words.said(words.FOR, "")
    name_hi = want.values.get("name_hi", "")
    if not name_hi and words.tight(label) == words.tight(auto[0]):
        name_hi = auto[1]
    made = Made("new", notes=list(want.notes))
    group = EventCategory(
        module=game,
        name=label[:120],
        name_hi=name_hi[:120],
        entry_type=kind,
        format=_format(want.values.get("played_as"), game, made),
        gender_filter=gender,
        age_min=ages[0],
        age_max=ages[1],
        module_signature=signature,
        registration_open=want.values.get("open", True),
    )
    values = _fitting(want.values, group, made)
    group.max_participants = values.get("places")
    for what in SIZES:
        setattr(group, what, values.get(what))
    group.save(force_insert=True)
    if blocks:
        group.source_modules.set(blocks)
    here.add_group(group)
    return group, made


def _format(played: str | None, game: ActivityModule, made: Made) -> str:
    """Judged and taking-part games have no draw (the same as on the page of a game)."""
    usual = default_bracket_format(game)
    if played is None or played == usual:
        return usual
    if played in BRACKETS and usual == EventCategory.Format.MANUAL:
        _never(made, "played_as")
        return usual
    return played


def change_group(
    here: Here,
    group: EventCategory,
    want: Wanted,
    facts: Facts,
    lang: str,
) -> Made:
    made = Made("same", notes=list(want.notes))
    was = {f: getattr(group, f) for f in _GROUP_BACK}
    gender, low, high = limits_of(group)
    now: dict[str, Any] = {
        "name_hi": group.name_hi,
        "played_as": group.format,
        "places": group.max_participants,
        "playing": group.playing,
        "squad_min": group.squad_min,
        "squad_max": group.squad_max,
        "open": group.registration_open,
        "play_format": group.entry_type,
        "for_whom": gender,
        "age_from": low,
        "age_to": high,
    }
    asked = dict(want.values)
    if facts.entry is not None and not same_entry(facts.entry, group.entry_type):
        asked["play_format"] = facts.entry
    if facts.gender is not None:
        asked["for_whom"] = facts.gender
    if facts.ages is not None:
        ages = dict(zip(("age_from", "age_to"), facts.ages, strict=True))
        # "Age up to: 16" alone changes that age and not the other one. "Under 16" says both.
        only = want.ages if len(want.ages) == 1 else list(ages)
        merged = tuple(ages[w] if w in only else now[w] for w in ages)
        if _in_order(merged):
            asked.update({w: ages[w] for w in only})
        else:
            _bad(made, only[0], ages[only[0]])
    asked = {w: v for w, v in asked.items() if v != now[w]}
    if not asked:
        return made
    entries = EventRegistration.objects.filter(category=group).exists()
    matches = Match.objects.filter(category=group).exists()
    for what, stop in (("play_format", entries), ("played_as", matches)):
        if what in asked and stop:
            made.notes.append({"code": "already_used", "what": what, "value": ""})
            asked.pop(what)
    asked = _fitting(asked, group, made)
    if "played_as" in asked:
        asked["played_as"] = _format(asked["played_as"], group.module, made)
        if asked["played_as"] == group.format:
            asked.pop("played_as")
    if not asked:
        return made
    fields = {
        "name_hi": "name_hi",
        "played_as": "format",
        "places": "max_participants",
        "playing": "playing",
        "squad_min": "squad_min",
        "squad_max": "squad_max",
        "open": "registration_open",
        "play_format": "entry_type",
        "for_whom": "gender_filter",
        "age_from": "age_min",
        "age_to": "age_max",
    }
    for what, value in asked.items():
        made.changes.append(Change(what, _shown(what, now[what], lang), _shown(what, value, lang)))
        setattr(group, fields[what], value)
    if {"play_format", "for_whom", "age_from", "age_to"} & set(asked):
        gender, low, high = limits_of(group)
        blocks = _blocks(here, group.entry_type, gender, (low, high))
        signature = build_signature(*blocks) if blocks else ""
        taken = any(
            g.pk != group.pk and g.module_signature == signature
            for g in here.groups[group.module_id]
        )
        group.module_signature = "" if taken else signature
        made.before["source_modules"] = [str(b.pk) for b in group.source_modules.all()]
        group.source_modules.set([] if taken else blocks)
    made.status = "changed"
    made.before.update(changed_fields(group, was))
    group.version += 1
    group.save()
    return made
