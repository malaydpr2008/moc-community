/**
 * Spec 074: a saved score as people read it: every number belongs to a side. The text "2–0 (25-0, 25-0)" of
 * the server says neither whose numbers these are nor what is being played. Pure: tested in plain Node.
 */

type Dict = Record<string, unknown>;
type Side = "A" | "B";

export interface SetsView {
  kind: "sets";
  sets: { a: number; b: number }[];
  /** Sets that are over, for each side. */
  won: [number, number];
  /** The set that is being played, or the last one: its number and its points. */
  set: number;
  points: [number, number];
  playing: boolean;
}
export interface InningsView {
  kind: "innings";
  /** null: this side has not batted yet. */
  sides: [{ runs: number; wickets: number; overs: string } | null, { runs: number; wickets: number; overs: string } | null];
}
export interface PointsView {
  kind: "points";
  points: [number, number];
}
export type ScoreView = SetsView | InningsView | PointsView;

const dict = (value: unknown): Dict | null => (value && typeof value === "object" && !Array.isArray(value) ? (value as Dict) : null);
const num = (value: unknown) => Number(value) || 0;

/** null when nobody has a point yet, and for games without points. */
export function scoreView(payload: unknown): ScoreView | null {
  const p = dict(payload);
  if (!p) return null;
  const sets = (Array.isArray(p.sets) ? (p.sets as unknown[]) : []).map((s) => ({ a: num(dict(s)?.a), b: num(dict(s)?.b) }));
  const won: [number, number] = [num(p.sets_won_a), num(p.sets_won_b)];
  const live = dict(p.live);
  if (p.rally_setup && live && !live.match_over) {
    const points: [number, number] = [num(live.a), num(live.b)];
    return sets.length || points[0] || points[1] ? { kind: "sets", sets, won, set: num(live.set) || 1, points, playing: true } : null;
  }
  if (sets.some((s) => s.a || s.b)) {
    const last = sets[sets.length - 1];
    return { kind: "sets", sets, won, set: sets.length, points: [last.a, last.b], playing: won[0] + won[1] < sets.length };
  }
  if (Array.isArray(p.innings)) {
    const of = (side: Side) => {
      const card = (p.innings as unknown[]).map(dict).find((c) => c?.side === side);
      const view = { runs: num(card?.runs), wickets: num(card?.wickets), overs: String(card?.overs ?? "0.0") };
      return view.runs || view.wickets || num(view.overs) ? view : null;
    };
    const sides: InningsView["sides"] = [of("A"), of("B")];
    return sides.some(Boolean) ? { kind: "innings", sides } : null;
  }
  if (p.score_a != null && p.score_b != null) return { kind: "points", points: [num(p.score_a), num(p.score_b)] };
  return null;
}

/** Who has more sets, or more points where there are no sets. */
export function ahead(score: ScoreView): Side | "" {
  const [a, b] = score.kind === "sets" ? score.won : score.kind === "points" ? score.points : [0, 0];
  return a > b ? "A" : b > a ? "B" : "";
}

/** The sets of a finished match from the side of the winner: "won by 2 sets to 1 (25–20, 18–25, 15–9)". */
export function winnerFirst(payload: unknown, winner: string | null | undefined): { a: number; b: number; points: string } | null {
  const score = scoreView(payload);
  if (score?.kind !== "sets" || (winner !== "A" && winner !== "B")) return null;
  const flip = winner === "B";
  const [a, b] = flip ? [score.won[1], score.won[0]] : score.won;
  // Somebody stopped, so the sets do not say who won.
  if (a <= b) return null;
  return { a, b, points: score.sets.map((s) => (flip ? `${s.b}–${s.a}` : `${s.a}–${s.b}`)).join(", ") };
}
