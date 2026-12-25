/** Spec 057, story 1: every match, race and stage programme of the event in one list, to find one quickly. */
import { winnerFirst } from "../score-view.ts";
import { sideName } from "../draw.ts";
import { hasWords, searchText, wordsOf } from "../find-words.ts";
import { pick, pickField } from "../pick.ts";
import { cameFrom, roundNumbers, type CameFrom } from "./came-from.ts";
import type { ProjectedScheduleBlock, ProjectedScheduleTrack } from "./schedule";
import { fitsScorer, type ScorerFilter, type ScoringNews } from "./scoring.ts";

export type RowState = "live" | "upcoming" | "finished";
export const ROW_STATES: readonly RowState[] = ["live", "upcoming", "finished"];

export interface MatchRow {
  id: string;
  /** The match, or the group of a race or a stage programme: what a scorer is given (spec 058). "" for anything else. */
  itemId: string;
  kind: "match" | "stage" | "race" | "program";
  state: RowState;
  /** The local date it belongs to; "" when nobody knows yet. */
  day: string;
  /** About when it begins; for what is live or over, when it began. */
  time: string | null;
  /** An event admin said that it starts soon. */
  soon: boolean;
  /** When it ended, to show the newest first. */
  ended: string;
  /** Who is on stage now, of a stage programme that runs. */
  onStage: string;
  /** Who plays. "" is a side that is not known yet. */
  names: string[];
  /** For a side that is not known: which match decides it. */
  from: (CameFrom | null)[];
  gameId: string;
  gameSlug: string;
  game: string;
  /** The same group of different games, such as "Women", is one filter. */
  groupKey: string;
  group: string;
  round: string;
  place: string;
  score: string;
  /** The sets of a finished match, those of the winner first. */
  sets: { a: number; b: number; points: string } | null;
  /** Who won, as in `names`; "" while nobody did or nobody knows. */
  winner: string;
  entryIds: string[];
  words: string;
}

type Text = string | null | undefined;
interface Named {
  id: string;
  name?: string;
  name_hi?: string;
}
export interface RowSource {
  modules: readonly (Named & { slug?: string; live_status?: string | null })[];
  categories: readonly (Named & { module_id: string; format?: string | null; winners_published?: boolean; registrations_count?: number; stage_state?: string })[];
  matches: readonly {
    id: string;
    category_id: string;
    status?: string;
    side_a_name?: string;
    side_b_name?: string;
    side_a_registration_id?: string | null;
    side_b_registration_id?: string | null;
    round_label?: string;
    round_label_hi?: string;
    stage?: string;
    bracket_position?: number | null;
    next_match_id?: string | null;
    next_match_slot?: string;
    scheduled_at?: string | null;
    soon_at?: string | null;
    started_at?: string | null;
    ended_at?: string | null;
    updated_at?: string;
    court_or_table?: string;
    winner_side?: string;
    is_draw?: boolean;
    score_payload?: unknown;
  }[];
  performances: readonly {
    id: string;
    category_id: string;
    performer_name?: string;
    status?: string;
  }[];
}

/** What people may type to find an entry: names in both scripts, team mates and villages. */
export type EntryWords = ReadonlyMap<string, readonly Text[]>;

export interface RowOptions {
  locale: string;
  /** The local date of a moment. */
  dayOf: (iso: string) => string;
  /** The date of day N of the event; "" without a date. */
  dateOfDay: (day: number) => string;
  entries: EntryWords;
  /** Everybody who is entered in a group: a stage programme is found by the name of who performs. */
  inGroup?: ReadonlyMap<string, readonly string[]>;
}

const MATCH_STATE: Record<string, RowState> = {
  SCHEDULED: "upcoming",
  IN_PROGRESS: "live",
  COMPLETED: "finished",
  WALKOVER: "finished",
};
const BLOCK_STATE: Record<string, RowState> = { QUEUED: "upcoming", IN_PROGRESS: "live", COMPLETED: "finished" };
const STAGE_STATE: Record<string, RowState> = { WAITING: "upcoming", LIVE: "live", OVER: "finished" };

const same = (a: string, b: string) => a.trim().toLocaleLowerCase() === b.trim().toLocaleLowerCase();
/** A result entered before its planned time: the plan says nothing about when it was. */
const begun = (plan: Text, ended: Text) => (plan && ended && plan > ended ? ended : (plan ?? ended));
const known = (name: Text) => (name && name !== "TBD" ? name : "");

function scoreOf(match: RowSource["matches"][number]): string {
  const payload = (match.score_payload ?? {}) as { summary?: unknown };
  const text = String(payload.summary ?? "").trim();
  // "Asha won" beside the winner's name says nothing new.
  return [`${match.side_a_name} won`, `${match.side_b_name} won`].includes(text) ? "" : text;
}

export function matchRows(source: RowSource, tracks: readonly ProjectedScheduleTrack[], options: RowOptions): MatchRow[] {
  const { locale, dayOf, dateOfDay, entries } = options;
  const games = new Map(source.modules.map((m) => [m.id, m]));
  const groups = new Map(source.categories.map((c) => [c.id, c]));
  const plan = new Map<string, { time: string | null; day: string; place: string; placeWords: Text[] }>();
  const programs: MatchRow[] = [];
  const planned = new Set<string>();

  const about = (categoryId: string | null | undefined, gameId?: string | null) => {
    const group = categoryId ? groups.get(categoryId) : undefined;
    const game = games.get(group?.module_id ?? gameId ?? "");
    return {
      gameId: game?.id ?? "",
      gameSlug: game?.slug ?? "",
      game: pickField(locale, game, "name"),
      groupKey: (group?.name || group?.name_hi || "").trim().toLocaleLowerCase(),
      group: pickField(locale, group, "name"),
      words: [game?.name, game?.name_hi, group?.name, group?.name_hi] as Text[],
    };
  };

  const hasRows = new Set(source.matches.map((x) => x.category_id));
  const stages = new Set(source.categories.filter((c) => c.stage_state).map((c) => c.id));
  const stageBlocks = new Map<string, ProjectedScheduleBlock>();
  for (const track of tracks) {
    const place = pick(locale, track.title, track.title_hi);
    const placeWords = [track.title, track.title_hi];
    const order = [...track.blocks].sort((a, b) => a.order_index - b.order_index);
    const reached = order.reduce((last, b, i) => (b.state === "IN_PROGRESS" || b.state === "COMPLETED" ? i : last), -1);
    for (const [at, block] of order.entries()) {
      const time = block.projected_start_at;
      const spot = { time, day: time ? dayOf(time) : dateOfDay(track.day_number), place, placeWords };
      if (block.match_id) {
        plan.set(block.match_id, spot);
        continue;
      }
      // A stage programme is one row. Schedules of before spec 062 have a line for each entry.
      if (block.category_id && stages.has(block.category_id)) {
        if (!plan.has(block.category_id)) plan.set(block.category_id, spot);
        if (!block.performance_id) stageBlocks.set(block.category_id, block);
        continue;
      }
      if (block.performance_id) continue;
      // Nobody presses a button for lunch: it is behind us once something after it has begun.
      if (!block.category_id && block.state === "QUEUED" && at < reached) continue;
      const race = Boolean(block.category_id) && !hasRows.has(block.category_id ?? "");
      // Its places are posted: it is over, also when nobody touched the plan.
      const state = race && groups.get(block.category_id ?? "")?.winners_published ? "finished" : BLOCK_STATE[block.state];
      if (!state) continue;
      const { words, ...what } = about(block.category_id, track.activity_module_id);
      const title = pick(locale, block.title, block.title_hi);
      if (block.category_id) planned.add(block.category_id);
      programs.push({
        ...what,
        id: block.id,
        itemId: race ? (block.category_id ?? "") : "",
        kind: race ? "race" : "program",
        state,
        day: spot.day,
        time: state === "upcoming" ? time : (block.actual_started_at ?? time),
        soon: false,
        ended: block.actual_ended_at ?? "",
        from: [],
        onStage: "",
        names: title && !same(title, what.game) && !same(title, what.group) ? [title] : [],
        round: "",
        place: same(place, what.game) ? "" : place,
        score: "",
        sets: null,
        winner: "",
        entryIds: [],
        words: searchText([...words, block.title, block.title_hi, ...placeWords]),
      });
    }
  }

  const comes = cameFrom(source.matches);
  const numbers = roundNumbers(source.matches);
  const matches = source.matches.flatMap((m): MatchRow[] => {
    const state = MATCH_STATE[m.status ?? "SCHEDULED"];
    if (!state || (m.score_payload as { bye?: unknown } | null | undefined)?.bye) return [];
    const { words, ...what } = about(m.category_id);
    const spot = plan.get(m.id);
    const coming = m.soon_at ?? spot?.time ?? m.scheduled_at ?? null;
    const time = state === "upcoming" ? coming : (m.started_at ?? begun(spot?.time ?? m.scheduled_at, m.ended_at) ?? null);
    const names = [m.side_a_name, m.side_b_name].map((n) => sideName(known(n), locale));
    const entryIds = [m.side_a_registration_id, m.side_b_registration_id].filter((x): x is string => Boolean(x));
    const place = spot?.place || (m.court_or_table ?? "");
    return [
      {
        ...what,
        id: m.id,
        itemId: m.id,
        kind: "match",
        state,
        day: time ? dayOf(time) : (spot?.day ?? ""),
        time,
        soon: state === "upcoming" && Boolean(m.soon_at),
        ended: state === "finished" ? (m.ended_at ?? time ?? "") : "",
        names,
        onStage: "",
        from: comes.get(m.id) ?? [],
        round: [pickField(locale, m, "round_label"), numbers.get(m.id)].filter(Boolean).join(" "),
        place: same(place, what.game) ? "" : place,
        score: scoreOf(m),
        sets: state === "finished" ? winnerFirst(m.score_payload, m.winner_side) : null,
        winner: state !== "finished" ? "" : m.winner_side === "A" ? (names[0] ?? "") : m.winner_side === "B" ? (names[1] ?? "") : "",
        entryIds,
        words: searchText([
          ...names,
          ...entryIds.flatMap((id) => entries.get(id) ?? []),
          ...words,
          m.round_label,
          m.round_label_hi,
          m.court_or_table,
          ...(spot?.placeWords ?? []),
        ]),
      },
    ];
  });

  const programmes = source.categories.flatMap((c): MatchRow[] => {
    const known = STAGE_STATE[c.stage_state ?? ""];
    const spot = plan.get(c.id);
    // Nobody is on its list, and nobody planned it.
    if (!known || (known === "upcoming" && !spot && c.registrations_count === 0)) return [];
    const { words, ...what } = about(c.id);
    const block = stageBlocks.get(c.id);
    // The schedule comes again and again, the groups only once.
    const state = block && block.state !== "QUEUED" ? (BLOCK_STATE[block.state] ?? known) : known;
    const now = source.performances.find((p) => p.category_id === c.id && p.status === "PERFORMING");
    const entryIds = [...(options.inGroup?.get(c.id) ?? [])];
    return [
      {
        ...what,
        id: c.id,
        itemId: c.id,
        kind: "stage",
        state,
        day: spot?.day ?? "",
        time: state === "upcoming" ? (spot?.time ?? null) : (block?.actual_started_at ?? spot?.time ?? null),
        soon: false,
        ended: state === "finished" ? (block?.actual_ended_at ?? "") : "",
        from: [],
        names: [],
        onStage: state === "live" ? (block?.on_stage ?? now?.performer_name ?? "") : "",
        round: "",
        place: spot && !same(spot.place, what.game) ? spot.place : "",
        score: "",
        sets: null,
        winner: "",
        entryIds,
        words: searchText([...words, ...entryIds.flatMap((id) => entries.get(id) ?? []), ...(spot?.placeWords ?? [])]),
      },
    ];
  });

  // Races that nobody has planned yet (FR-002).
  const races = source.categories
    .filter((c) => c.format === "DIRECT_PODIUM" && !planned.has(c.id) && !hasRows.has(c.id))
    // A race without anybody is not on, whatever its game says.
    .filter((c) => c.winners_published || c.registrations_count !== 0)
    .map((c): MatchRow => {
      const { words, ...what } = about(c.id);
      const live = games.get(c.module_id)?.live_status;
      return {
        ...what,
        id: c.id,
        itemId: c.id,
        kind: "race",
        state: c.winners_published || live === "COMPLETED" ? "finished" : live === "LIVE" ? "live" : "upcoming",
        day: "",
        time: null,
        soon: false,
        ended: "",
        from: [],
        onStage: "",
        names: [],
        round: "",
        place: "",
        score: "",
        sets: null,
        winner: "",
        entryIds: [],
        words: searchText(words),
      };
    });

  return [...matches, ...programmes, ...programs, ...races];
}

export interface RowFilter {
  text: string;
  state: RowState | "";
  day: string;
  game: string;
  group: string;
  mine: boolean;
  /** For the admins and the volunteers who score. */
  scorer: ScorerFilter;
}

export const NO_FILTER: RowFilter = { text: "", state: "", day: "", game: "", group: "", mine: false, scorer: "" };

/** What the state buttons count too, so it leaves the state itself out. */
export function findRows(rows: readonly MatchRow[], by: Omit<RowFilter, "state">, own: ReadonlySet<string>, scoring: ScoringNews | null = null): MatchRow[] {
  const words = wordsOf(by.text);
  return rows.filter(
    (r) =>
      (!by.day || r.day === by.day) &&
      (!by.game || r.gameSlug === by.game) &&
      (!by.group || r.groupKey === by.group) &&
      fitsScorer(scoring, r.itemId, by.scorer) &&
      (!by.mine || r.entryIds.some((id) => own.has(id))) &&
      hasWords(r.words, words),
  );
}

const LAST = "9";

/** Live, then what comes next, then what is over with the newest first. */
export function inSections(rows: readonly MatchRow[]): { state: RowState; rows: MatchRow[] }[] {
  const early = (a: MatchRow, b: MatchRow) => (a.time ?? (a.day || LAST)).localeCompare(b.time ?? (b.day || LAST));
  // A match whose sides nobody knows yet helps nobody among those of the same time.
  const open = (r: MatchRow) => (r.kind === "match" && r.names.every((n) => !n) ? 1 : 0);
  return ROW_STATES.map((state) => ({
    state,
    rows: rows
      .filter((r) => r.state === state)
      .sort((a, b) => (state === "finished" ? b.ended.localeCompare(a.ended) : early(a, b) || open(a) - open(b))),
  })).filter((s) => s.rows.length > 0);
}

/** For an empty list: how many there would be without this filter, only where it helps. */
export function whatHelps(rows: readonly MatchRow[], by: RowFilter, own: ReadonlySet<string>, scoring: ScoringNews | null = null): { filter: keyof RowFilter; count: number }[] {
  const count = (f: RowFilter) => findRows(rows, f, own, scoring).filter((r) => !f.state || r.state === f.state).length;
  return (["scorer", "mine", "group", "game", "day", "state", "text"] as const)
    .filter((key) => by[key])
    .map((key) => ({ filter: key, count: count({ ...by, [key]: NO_FILTER[key] }) }))
    .filter((x) => x.count > 0);
}

const NAMES = { text: "q", state: "show", day: "day", game: "game", group: "group" } as const;

/** The filters stand in the address, so a link or the Back button brings the same list. */
export function toQuery(filter: RowFilter): string {
  const query = new URLSearchParams();
  for (const key of Object.keys(NAMES) as (keyof typeof NAMES)[]) {
    const value = filter[key].trim();
    if (value) query.set(NAMES[key], value);
  }
  if (filter.mine) query.set("mine", "1");
  if (filter.scorer) query.set("scorer", filter.scorer);
  const text = query.toString();
  return text ? `?${text}` : "";
}

export function fromQuery(search: string): RowFilter {
  const query = new URLSearchParams(search);
  const state = query.get(NAMES.state) as RowState;
  const scorer = query.get("scorer");
  return {
    text: query.get(NAMES.text) ?? "",
    state: ROW_STATES.includes(state) ? state : "",
    day: query.get(NAMES.day) ?? "",
    game: query.get(NAMES.game) ?? "",
    group: query.get(NAMES.group) ?? "",
    mine: query.get("mine") === "1",
    scorer: scorer === "asked" || scorer === "free" ? scorer : "",
  };
}
