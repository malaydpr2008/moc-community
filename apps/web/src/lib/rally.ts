/**
 * Spec 032 Release C: point by point for games played in sets, on the phone. The same rules as
 * the server (api `events/services/rally.py`); both replay the scripted matches in
 * `apps/api/events/tests/fixtures/rally_scripts.json` in their tests.
 *
 * The points live in the match's `score_payload` (`points`, `rally_setup`) and save through the
 * match outbox like the balls of an innings game, so they are kept offline and never arrive twice.
 */

export type Side = "A" | "B";
type MaybeSide = Side | "";

export interface RallyPoint {
  id: string;
  side: Side;
}

/**
 * Who serves after a point, and who begins the next set. RALLY: whoever won the point; the sides take turns
 * to begin. RALLY_WINNER: the same, but the winner of a set also begins the next one. TWO_EACH: two serves for
 * each side in turn, and one each once both are a point away from the end of the set.
 */
export const SERVE_RULES = ["RALLY", "RALLY_WINNER", "TWO_EACH"] as const;
export type ServeRule = (typeof SERVE_RULES)[number];

export interface RallyRules {
  best_of: number;
  points: number;
  /** Points in the deciding set. */
  last_points: number;
  win_by_two: boolean;
  /** Whoever reaches so many points wins the set with one point more. 0: it goes on. */
  cap?: number;
  /** Missing in a match that began before there were such rules: it goes on as it began. */
  serve_rule?: ServeRule;
}

export interface RallySetup extends RallyRules {
  /** Who serves first in each set; "" = the sides take turns. */
  serves: MaybeSide[];
}

export interface RallyLive {
  set: number;
  a: number;
  b: number;
  target: number;
  serving: MaybeSide;
  /** Sides that win the set (or the match) with the next point: "", "A", "B" or "AB". */
  set_point: string;
  match_point: string;
  match_over: boolean;
  winner: MaybeSide;
}

export interface RallyResult {
  sets: { a: number; b: number }[];
  sets_won_a: number;
  sets_won_b: number;
  summary: string;
  live: RallyLive;
}

type Dict = Record<string, unknown>;
const other = (s: Side): Side => (s === "A" ? "B" : "A");

const whole = (value: unknown, fallback: number, high: number): number => {
  const n = Number(value);
  return Number.isInteger(n) && n >= 1 && n <= high ? n : fallback;
};

/** A 25-point game has a 15-point deciding set; other games play every set the same. */
export const defaultLastPoints = (points: number): number => (points === 25 ? 15 : points);

/** Games to 21 for one or two players end at 30-29 at the latest; others go on. 0: no end. */
export const defaultCap = (config: Dict | null | undefined, points: number): number =>
  points === 21 && config?.allow_doubles !== false ? 30 : 0;

const isServeRule = (value: unknown): value is ServeRule => SERVE_RULES.includes(value as ServeRule);

/** The usual rule for games of this length, until the settings of the game say otherwise. */
export const defaultServe = (config: Dict | null | undefined, points: number): ServeRule =>
  points === 11 ? "TWO_EACH" : points === 21 && config?.allow_doubles !== false ? "RALLY_WINNER" : "RALLY";

/** The rules a new match starts with, from the game's settings. */
export function rulesFrom(config: Dict | null | undefined): RallyRules {
  const points = whole(config?.points_to_win, 25, 200);
  return {
    best_of: whole(config?.best_of, 3, 9),
    points,
    last_points: whole(config?.last_set_points, defaultLastPoints(points), 200),
    win_by_two: config?.win_by_two !== false,
    cap: capFrom(config, points),
    serve_rule: isServeRule(config?.serve_rule) ? config.serve_rule : defaultServe(config, points),
  };
}

function capFrom(config: Dict | null | undefined, points: number): number {
  const set = config?.points_cap;
  return set === undefined || set === null || set === "" ? defaultCap(config, points) : whole(set, 0, 400);
}

/** The saved points and rules of a match; `setup` is null until it is scored point by point. */
export function rallyFrom(payload: Dict | null | undefined): { points: RallyPoint[]; setup: RallySetup | null } {
  const raw = payload?.rally_setup;
  if (!raw || typeof raw !== "object") return { points: [], setup: null };
  const s = raw as Partial<RallySetup>;
  return {
    points: Array.isArray(payload?.points) ? (payload.points as RallyPoint[]) : [],
    setup: {
      best_of: whole(s.best_of, 3, 9),
      points: whole(s.points, 25, 200),
      last_points: whole(s.last_points, 15, 200),
      win_by_two: s.win_by_two !== false,
      // A match that began before there was such an end has none.
      cap: whole(s.cap, 0, 400),
      serve_rule: isServeRule(s.serve_rule) ? s.serve_rule : "RALLY",
      serves: Array.isArray(s.serves) ? s.serves : [],
    },
  };
}

/** Open the point-by-point screen for this match? The game's setting, or points already saved. */
export function usesRally(
  match: { module_template_type?: string | null; module_template_config?: unknown; score_payload?: unknown } | null | undefined,
): boolean {
  if (match?.module_template_type !== "SETS_POINTS") return false;
  const config = (match.module_template_config ?? {}) as Dict;
  return Boolean(config.rally_scoring) || Boolean((match.score_payload as Dict | null | undefined)?.rally_setup);
}

/** The side chosen for this set. Or else the sides take turns, or the winner of the last one. */
function firstServer(serves: MaybeSide[], index: number, winners: Side[], rule: ServeRule): Side {
  let side: Side = "A";
  for (let i = 0; i <= index; i += 1) {
    side = serves[i] || (i === 0 ? side : rule === "RALLY_WINNER" ? winners[i - 1] : other(side));
  }
  return side;
}

/** Two serves for each side in turn, and one each once both are a point away from the end. */
function nextServer(first: Side, score: Record<Side, number>, target: number): Side {
  const played = score.A + score.B;
  const both = 2 * (target - 1);
  const turns = Math.min(score.A, score.B) < target - 1 ? Math.floor(played / 2) : both / 2 + played - both;
  return turns % 2 === 0 ? first : other(first);
}

export function replayRally(points: RallyPoint[], setup: RallySetup): RallyResult {
  const need = Math.floor(setup.best_of / 2) + 1;
  const rule = setup.serve_rule ?? "RALLY";
  const target = (i: number) => (setup.best_of > 1 && i === setup.best_of - 1 ? setup.last_points : setup.points);
  const won = (mine: number, theirs: number, i: number) => {
    if (mine < target(i)) return false;
    const cap = setup.cap ?? 0;
    if (!setup.win_by_two || (cap > target(i) && mine >= cap)) return mine > theirs;
    return mine - theirs >= 2;
  };

  const sets: { a: number; b: number }[] = [];
  const setsWon = { A: 0, B: 0 };
  const winners: Side[] = [];
  let index = 0;
  let score = { A: 0, B: 0 };
  let began = firstServer(setup.serves, 0, winners, rule);
  let serving: MaybeSide = began;
  let over = false;
  for (const { side } of points) {
    if (over) break;
    score[side] += 1;
    serving = rule === "TWO_EACH" ? nextServer(began, score, target(index)) : side;
    if (!won(score[side], score[other(side)], index)) continue;
    setsWon[side] += 1;
    winners.push(side);
    sets.push({ a: score.A, b: score.B });
    if (setsWon[side] === need || sets.length === setup.best_of) {
      over = true;
      serving = "";
    } else {
      index += 1;
      score = { A: 0, B: 0 };
      began = firstServer(setup.serves, index, winners, rule);
      serving = began;
    }
  }
  if (!over && (score.A || score.B)) sets.push({ a: score.A, b: score.B });

  let setPoint = "";
  let matchPoint = "";
  if (!over) {
    for (const side of ["A", "B"] as const) {
      if (!won(score[side] + 1, score[other(side)], index)) continue;
      setPoint += side;
      if (setsWon[side] + 1 === need) matchPoint += side;
    }
  }
  const parts = sets.map((s) => `${s.a}-${s.b}`).join(", ");
  return {
    sets,
    sets_won_a: setsWon.A,
    sets_won_b: setsWon.B,
    summary: parts ? `${setsWon.A}–${setsWon.B} (${parts})` : "",
    live: {
      set: index + 1,
      a: score.A,
      b: score.B,
      target: target(index),
      serving,
      set_point: setPoint,
      match_point: matchPoint,
      match_over: over,
      winner: !over || setsWon.A === setsWon.B ? "" : setsWon.A > setsWon.B ? "A" : "B",
    },
  };
}

/** The live block of a match in a list or the live feed (which carry no points). */
export function rallyLiveFrom(payload: unknown): (RallyLive & { sets_won_a: number; sets_won_b: number }) | null {
  if (!payload || typeof payload !== "object") return null;
  const p = payload as Dict;
  if (!p.rally_setup || !p.live || typeof p.live !== "object") return null;
  return { ...(p.live as RallyLive), sets_won_a: Number(p.sets_won_a) || 0, sets_won_b: Number(p.sets_won_b) || 0 };
}
