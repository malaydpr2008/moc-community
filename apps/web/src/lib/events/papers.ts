/**
 * Spec 081: the papers of an event. Which of them a game needs, for which of its matches, how many pages they make, and
 * what the codes to hang up open. Pure: tested in plain Node (papers.test.ts).
 */
import { cannotEndLevel, sideName } from "../draw.ts";
import { COMMUNITY_TIME_ZONE } from "./dates.ts";
import { printMatchKey } from "./innings-sheet.ts";

/** What can be printed for one game, in the order in which it is needed. */
export const GAME_PAPERS = [
  "draw",
  "cards",
  "points",
  "innings",
  "superOver",
  "places",
  "stage",
  "teams",
  "winners",
  "code",
] as const;
export type GamePaper = (typeof GAME_PAPERS)[number];

/** What is printed for the whole event. */
export const EVENT_PAPERS = ["signup", "late", "schedule", "codes", "winners"] as const;
export type EventPaper = (typeof EVENT_PAPERS)[number];

export interface PaperGroup {
  entry_type?: string;
  format?: string;
}
export interface PaperGame {
  template_type?: string;
  template_config?: unknown;
  categories: readonly PaperGroup[];
}

const STAGE = new Set(["JUDGE_RUBRIC", "PARTICIPATION"]);

export type GroupKind = "matches" | "race" | "stage";

/** How a group is decided: by matches, by a first, second and third place, or one after the other on a stage. */
export function groupKind(game: Pick<PaperGame, "template_type">, group: PaperGroup | undefined): GroupKind {
  if (group?.format === "DIRECT_PODIUM") return "race";
  return STAGE.has(game.template_type ?? "") ? "stage" : "matches";
}

/** What a page of the game is about: matches if it has any, else its races, else the stage. */
export function gameKind(game: PaperGame): GroupKind {
  const kinds = (game.categories.length ? game.categories : [undefined]).map((g) => groupKind(game, g));
  return kinds.find((k) => k === "matches") ?? kinds.find((k) => k === "race") ?? "stage";
}

/** Whether this group has a sheet of this kind. */
export function paperFits(paper: GamePaper, game: Pick<PaperGame, "template_type" | "template_config">, group: PaperGroup | undefined): boolean {
  const kind = groupKind(game, group);
  const innings = game.template_type === "CRICKET_INNINGS";
  switch (paper) {
    case "places":
    case "stage":
      return kind === (paper === "places" ? "race" : "stage");
    case "teams":
      return kind !== "stage" && (group?.entry_type === "TEAM" || (innings && kind === "matches"));
    case "points":
      // With a queen a board is counted at its end, and nobody serves.
      return kind === "matches" && game.template_type === "SETS_POINTS" && !(game.template_config as { track_queen?: boolean } | null)?.track_queen;
    case "innings":
    case "superOver":
      return kind === "matches" && innings;
    case "cards":
    case "draw":
      return kind === "matches";
    default:
      return true;
  }
}

/** A game without groups still has empty sheets of its kind. */
export function papersOf(game: PaperGame): GamePaper[] {
  const groups = game.categories.length ? game.categories : [undefined];
  return GAME_PAPERS.filter((p) => (p === "winners" ? game.categories.length > 0 : groups.some((g) => paperFits(p, game, g))));
}

/** Of these somebody may want empty ones too: for matches that nobody planned, and for teams that come late. */
export const HAS_EMPTY: ReadonlySet<GamePaper> = new Set<GamePaper>(["cards", "points", "innings", "superOver", "teams"]);

/** Papers with one sheet or card for each match. */
export const PER_MATCH: ReadonlySet<GamePaper> = new Set<GamePaper>(["cards", "points", "innings", "superOver"]);

export interface PapersView {
  paper: EventPaper | "";
  game: string;
  group: string;
  tick: GamePaper[];
}

export function readPapers(params: { get(name: string): string | null }): PapersView {
  const ticked = (params.get("tick") ?? "").split(",");
  return {
    paper: EVENT_PAPERS.find((p) => p === params.get("paper")) ?? "",
    game: params.get("game") ?? "",
    group: params.get("group") ?? "",
    tick: GAME_PAPERS.filter((p) => ticked.includes(p)),
  };
}

export function papersHref(slug: string, to: Partial<PapersView> = {}): string {
  const query = new URLSearchParams();
  for (const name of ["paper", "game", "group"] as const) if (to[name]) query.set(name, to[name]);
  if (to.tick?.length) query.set("tick", to.tick.join(","));
  const text = query.toString().replaceAll("%2C", ",");
  return `/work/events/${encodeURIComponent(slug)}/paperwork${text ? `?${text}` : ""}`;
}

export interface PaperMatch {
  match_number: number;
  round_number: number;
  round_label?: string | null;
  round_label_hi?: string | null;
  status?: string | null;
  is_bye?: boolean;
  scheduled_at?: string | null;
}
interface MatchGroup<M> {
  id: string;
  matches: readonly M[];
}

const isOver = (m: PaperMatch) => m.status === "COMPLETED" || m.status === "WALKOVER";
const roundOf = (m: PaperMatch) => (m.round_label ?? "").trim() || `#${m.round_number}`;

function dayOf(m: PaperMatch): string {
  if (!m.scheduled_at) return "";
  return new Intl.DateTimeFormat("en-CA", { timeZone: COMMUNITY_TIME_ZONE, year: "numeric", month: "2-digit", day: "2-digit" }).format(
    new Date(m.scheduled_at),
  );
}

export interface MatchChoices {
  all: number;
  /** Not finished yet. */
  open: number;
  days: { value: string; day: string; count: number }[];
  rounds: { value: string; round: number; label: string; label_hi: string; count: number }[];
}

/** Which matches somebody can ask for: all, those still to play, one day, or one round. A single match has its own key. */
export function matchChoices<M extends PaperMatch>(groups: readonly MatchGroup<M>[]): MatchChoices {
  const matches = groups.flatMap((g) => g.matches.filter((m) => !m.is_bye));
  const days = new Map<string, number>();
  const rounds = new Map<string, MatchChoices["rounds"][number]>();
  for (const m of matches) {
    const day = dayOf(m);
    if (day) days.set(day, (days.get(day) ?? 0) + 1);
    const label = roundOf(m);
    const seen = rounds.get(label);
    if (seen) {
      seen.count += 1;
      seen.round = Math.max(seen.round, m.round_number);
    } else {
      const words = (m.round_label ?? "").trim();
      rounds.set(label, { value: `round:${label}`, round: m.round_number, label: words, label_hi: (m.round_label_hi ?? "").trim(), count: 1 });
    }
  }
  return {
    all: matches.length,
    open: matches.filter((m) => !isOver(m)).length,
    days: [...days].sort(([a], [b]) => a.localeCompare(b)).map(([day, count]) => ({ value: `day:${day}`, day, count })),
    rounds: [...rounds.values()].sort((a, b) => a.round - b.round),
  };
}

/** The same groups with only the matches of this choice. An unknown choice is all of them. */
export function onlyMatches<M extends PaperMatch, G extends MatchGroup<M>>(groups: readonly (G & MatchGroup<M>)[], choice: string): G[] {
  const [kind, wanted] = [choice.split(":", 1)[0], choice.slice(choice.indexOf(":") + 1)];
  const fits = (group: string, m: M): boolean => {
    if (m.is_bye) return false;
    if (kind === "open") return !isOver(m);
    if (kind === "day") return dayOf(m) === wanted;
    if (kind === "round") return roundOf(m) === wanted;
    if (kind === "one") return printMatchKey(group, m.match_number) === wanted;
    return true;
  };
  return groups.map((g) => ({ ...g, matches: g.matches.filter((m) => fits(g.id, m)) }));
}

export interface PaperSides {
  stage?: string | null;
  side_a_name?: string | null;
  side_a_name_hi?: string | null;
  side_a_from?: number | null;
  side_b_name?: string | null;
  side_b_name_hi?: string | null;
  side_b_from?: number | null;
}

/** Who plays on this side, in one language, or which match decides it. Empty while nobody can know. */
export function sideWords(locale: "en" | "hi", match: PaperSides, side: "a" | "b"): { text: string; known: boolean } {
  const english = (match[`side_${side}_name`] ?? "").trim();
  const hindi = (match[`side_${side}_name_hi`] ?? "").trim();
  const name = (locale === "hi" ? hindi : english) || english || hindi;
  if (name) {
    // "A1" stands for the first of group A until the groups are over.
    const words = sideName(name, locale);
    return { text: words, known: words === name };
  }
  const from = match[`side_${side}_from`];
  if (!from) return { text: "", known: false };
  const loser = match.stage === "THIRD";
  const text =
    locale === "hi"
      ? `मैच\u00a0${from} ${loser ? "में हारने वाला" : "का विजेता"}`
      : `${loser ? "Loser" : "Winner"} of match\u00a0${from}`;
  return { text, known: false };
}

/** Whether the paper of a match has a place to tick "level". */
export const mayEndLevel = (
  config: Record<string, unknown> | null | undefined,
  template: string,
  match: { category_format?: string; stage?: string },
): boolean => template !== "SETS_POINTS" && config?.allow_draw !== false && !cannotEndLevel(match);

/** Everybody against everybody fits on a page only for a few; more get their list of matches and a table to fill in. */
export const CROSS_TABLE = 9;

/** The entries of each part of a league, in the order of the list: one part, or one for each letter. */
export function leagueParts<P extends { registration_id: string }>(
  people: readonly P[],
  matches: readonly { group_label?: string | null; side_a_registration_id?: string | null; side_b_registration_id?: string | null }[],
): { letter: string; people: P[] }[] {
  const letters = [...new Set(matches.map((m) => (m.group_label ?? "").trim()))].filter(Boolean).sort();
  if (letters.length === 0) return [{ letter: "", people: [...people] }];
  return letters.map((letter) => {
    const here = new Set(matches.filter((m) => m.group_label === letter).flatMap((m) => [m.side_a_registration_id, m.side_b_registration_id]));
    return { letter, people: people.filter((p) => here.has(p.registration_id)) };
  });
}

/** A4 with the same edge on all sides, in millimetres. */
export const PAGE = { width: 210, height: 297, edge: 10 } as const;

export const byParts = <T>(rows: readonly T[], size: number): T[][] =>
  Array.from({ length: Math.ceil(rows.length / size) }, (_, i) => rows.slice(i * size, (i + 1) * size));

/**
 * The page that a code to hang up opens. Short, so that the picture stays coarse and cheap phones can read it. Without
 * Hindi in the address every phone gets its own language.
 */
export function visitorPath(lang: "en" | "hi" | "both", slug: string, game?: string | null, group?: string | null): string {
  const page = `${lang === "hi" ? "/hi" : ""}/events/${encodeURIComponent(slug)}`;
  if (!game) return page;
  return `${page}/activities/${encodeURIComponent(game)}${group ? `?group=${group.slice(0, 8)}` : ""}`;
}

/** The group that such an address names; it has only the beginning of its id. */
export function groupOfCode<T extends { id: string }>(groups: readonly T[], code: string | null | undefined): T | undefined {
  return code && code.length >= 6 ? groups.find((g) => g.id.startsWith(code.toLowerCase())) : undefined;
}
