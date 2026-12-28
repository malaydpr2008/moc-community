/**
 * Spec 057 FR-021: is this score the end of the match? The same rules as the server
 * (api `events/services/final_score.py`); both read `apps/api/events/tests/fixtures/final_scores.json`
 * in their tests. The phone asks first, so that a wrong score is seen at once, also without internet.
 */

import { rulesFrom, type RallyRules } from "./rally.ts";

export type ScoreProblem = "" | "score_needed" | "score_not_final";
export interface SetScore {
  a: number;
  b: number;
}

export interface FinalRules extends RallyRules {
  /** The last board can bring more points than are needed. */
  open_end: boolean;
}

type Dict = Record<string, unknown>;

export function finalRules(config: Dict | null | undefined): FinalRules {
  const rules = { ...rulesFrom({ points_to_win: 21, ...(config ?? {}) }), open_end: Boolean(config?.track_queen) };
  // Boards are all alike: no shorter last one, and no lead of two.
  return rules.open_end ? { ...rules, last_points: Number(config?.last_set_points) || rules.points, win_by_two: false } : rules;
}

/** One set as it stands at its last point: 21-15 and 24-22, but not 25-3 in a game to 21. */
export function setIsOver(a: number, b: number, target: number, rules: Omit<FinalRules, "best_of" | "points" | "last_points">): boolean {
  const high = Math.max(a, b);
  const low = Math.min(a, b);
  if (high < target || high === low) return false;
  if (rules.open_end) return true;
  if (!rules.win_by_two) return high === target;
  const cap = (rules.cap ?? 0) > target ? (rules.cap ?? 0) : 0;
  if (cap && high >= cap) return high === cap && low >= cap - 2;
  return high === target ? high - low >= 2 : high - low === 2;
}

export function setsProblem(sets: readonly SetScore[], rules: FinalRules): ScoreProblem {
  if (!sets.length) return "score_needed";
  const need = Math.floor(rules.best_of / 2) + 1;
  const won = { A: 0, B: 0 };
  for (const [i, { a, b }] of sets.entries()) {
    // Somebody had won before this set.
    if (i >= rules.best_of || won.A === need || won.B === need) return "score_not_final";
    const last = rules.best_of > 1 && i === rules.best_of - 1;
    if (!setIsOver(a, b, last ? rules.last_points : rules.points, rules)) return "score_not_final";
    won[a > b ? "A" : "B"] += 1;
  }
  return won.A === need || won.B === need || sets.length === rules.best_of ? "" : "score_not_final";
}

/** The last set is not over by the rules of the game. Earlier ones are: play went on. */
export function stillRunning(sets: readonly SetScore[], rules: FinalRules): boolean {
  const now = sets.at(-1);
  if (!now) return false;
  const last = rules.best_of > 1 && sets.length === rules.best_of;
  return !setIsOver(now.a, now.b, last ? rules.last_points : rules.points, rules);
}

/** Who won by these sets; "" when they are level. */
export function setsWinner(sets: readonly SetScore[]): "A" | "B" | "" {
  const a = sets.filter((s) => s.a > s.b).length;
  const b = sets.filter((s) => s.b > s.a).length;
  return a === b ? "" : a > b ? "A" : "B";
}

/** How many sets to ask for: as many as somebody needs to win, and one more while nobody has. */
export function setsToAsk(typed: readonly (SetScore | null)[], rules: Pick<FinalRules, "best_of">): number {
  const need = Math.floor(rules.best_of / 2) + 1;
  for (let count = need; count < rules.best_of; count += 1) {
    const sets = typed.slice(0, count);
    if (sets.length < count || sets.some((s) => s === null)) return count;
    const done = sets as SetScore[];
    if (done.filter((s) => s.a > s.b).length >= need || done.filter((s) => s.b > s.a).length >= need) return count;
  }
  return rules.best_of;
}

/** Two typed innings of which the second is over: the runs are there, all are out, or the overs are. */
export function inningsAreOver(
  innings: readonly { runs: number; wickets: number; overs: string; closed?: boolean }[],
  config: Dict | null | undefined,
): boolean {
  const [first, second] = innings;
  if (!first || !second) return false;
  const [overs = 0, balls = 0] = String(second.overs).split(".").map(Number);
  const size = Number(config?.players_per_team) || 11;
  const all = Number(config?.overs_per_side) || 10;
  const played = second.wickets >= Math.max(1, size - 1) || overs * 6 + balls >= all * 6;
  return second.runs > first.runs || played || Boolean(second.closed);
}
