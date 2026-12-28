/**
 * Spec 018: the full scorecard of an innings, and the same checks the server runs
 * (api `events/services/innings.py`), so the Scorer sees what does not add up before saving.
 */

export type Side = "A" | "B";

export const HOW_OUT = [
  "not_out",
  "bowled",
  "caught",
  "lbw",
  "run_out",
  "stumped",
  "hit_wicket",
  "retired_hurt",
  "retired_out",
  "did_not_bat",
] as const;
export type HowOut = (typeof HOW_OUT)[number];
export const BOWLER_WICKETS: readonly HowOut[] = ["bowled", "caught", "lbw", "stumped", "hit_wicket"];
export const OUT: readonly HowOut[] = [...BOWLER_WICKETS, "run_out", "retired_out"];
export const NEEDS_FIELDER: readonly HowOut[] = ["caught", "run_out", "stumped"];
export const EXTRAS = ["byes", "leg_byes", "wides", "no_balls", "penalties"] as const;
export type ExtraKey = (typeof EXTRAS)[number];

export interface BatRow {
  member_id: string;
  runs: number;
  balls: number;
  fours: number;
  sixes: number;
  how_out: HowOut;
  bowler_id: string;
  fielder_id: string;
}
export interface BowlRow {
  member_id: string;
  overs: string;
  maidens: number;
  runs: number;
  wickets: number;
  wides: number;
  no_balls: number;
}
export interface FallRow {
  score: number;
  over: string;
  batter_id: string;
}
export interface Innings {
  side: Side;
  /** As typed; empty means "work it out from the card". */
  runs: string;
  wickets: string;
  overs: string;
  batting: BatRow[];
  bowling: BowlRow[];
  extras: Record<ExtraKey, number>;
  fall_of_wickets: FallRow[];
}

export type Problem =
  | { code: "total_mismatch"; side: Side; card: number; total: number }
  | { code: "wickets_mismatch"; side: Side; out: number; total: number }
  | { code: "bowler_wickets"; side: Side; bowlers: number; allowed: number }
  | { code: "overs_limit"; side: Side; overs: string; limit: number }
  | { code: "bowling_overs"; side: Side; bowled: string; overs: string }
  | { code: "twice"; side: Side; member_id: string }
  | { code: "not_in_lineup"; side: Side; member_id: string }
  | { code: "no_lineup"; side: Side }
  | { code: "bad_overs"; side: Side };

const OVERS = /^\d+(\.[0-5])?$/;

export function validOvers(text: string): boolean {
  return OVERS.test(text.trim() || "0");
}

/** "3.4" -> 22 balls; bad text counts as 0 (it is flagged separately). */
export function balls(overs: string): number {
  const text = overs.trim() || "0";
  if (!OVERS.test(text)) return 0;
  const [whole, part] = text.split(".");
  return Number(whole) * 6 + Number(part ?? 0);
}

export function oversText(count: number): string {
  return `${Math.floor(count / 6)}.${count % 6}`;
}

export function num(value: unknown): number {
  const n = Math.floor(Number(value));
  return Number.isFinite(n) && n > 0 ? n : 0;
}

export function cardRuns(inn: Innings): number {
  return inn.batting.reduce((s, b) => s + b.runs, 0) + EXTRAS.reduce((s, k) => s + inn.extras[k], 0);
}

export function cardWickets(inn: Innings): number {
  return inn.batting.filter((b) => OUT.includes(b.how_out)).length;
}

export function bowledBalls(inn: Innings): number {
  return inn.bowling.reduce((s, b) => s + balls(b.overs), 0);
}

/** The totals that will be saved: what was typed, else what the card says. */
export function totals(inn: Innings): { runs: number; wickets: number; overs: string } {
  return {
    runs: inn.runs.trim() === "" ? cardRuns(inn) : num(inn.runs),
    wickets: inn.wickets.trim() === "" ? cardWickets(inn) : num(inn.wickets),
    overs:
      inn.overs.trim() === "" ? oversText(bowledBalls(inn)) : validOvers(inn.overs) ? oversText(balls(inn.overs)) : inn.overs,
  };
}

export function hasCard(inn: Innings): boolean {
  return inn.batting.length > 0 || inn.bowling.length > 0;
}

export function checkInnings(
  inn: Innings,
  opts: { overLimit: number; battingSide?: string[]; fieldingSide?: string[] },
): Problem[] {
  const side = inn.side;
  const out: Problem[] = [];
  const t = totals(inn);
  if (!validOvers(t.overs) || inn.bowling.some((b) => !validOvers(b.overs))) {
    out.push({ code: "bad_overs", side });
  }
  const card = cardRuns(inn);
  if (card !== t.runs) out.push({ code: "total_mismatch", side, card, total: t.runs });
  const outCount = cardWickets(inn);
  if (outCount !== t.wickets) out.push({ code: "wickets_mismatch", side, out: outCount, total: t.wickets });
  const forBowlers = inn.batting.filter((b) => BOWLER_WICKETS.includes(b.how_out)).length;
  const byBowlers = inn.bowling.reduce((s, b) => s + b.wickets, 0);
  if (byBowlers > forBowlers) out.push({ code: "bowler_wickets", side, bowlers: byBowlers, allowed: forBowlers });
  const innBalls = balls(t.overs);
  if (innBalls > opts.overLimit * 6) out.push({ code: "overs_limit", side, overs: t.overs, limit: opts.overLimit });
  if (inn.bowling.length) {
    const bowled = bowledBalls(inn);
    if (bowled !== innBalls) out.push({ code: "bowling_overs", side, bowled: oversText(bowled), overs: t.overs });
  }
  for (const rows of [inn.batting, inn.bowling]) {
    const seen = new Set<string>();
    for (const r of rows) {
      if (seen.has(r.member_id)) out.push({ code: "twice", side, member_id: r.member_id });
      seen.add(r.member_id);
    }
  }
  if (!opts.battingSide || !opts.fieldingSide) {
    out.push({ code: "no_lineup", side });
    return out;
  }
  for (const b of inn.batting) {
    if (!opts.battingSide.includes(b.member_id)) out.push({ code: "not_in_lineup", side, member_id: b.member_id });
    for (const id of [b.fielder_id, b.bowler_id]) {
      if (id && !opts.fieldingSide.includes(id)) out.push({ code: "not_in_lineup", side, member_id: id });
    }
  }
  for (const b of inn.bowling) {
    if (!opts.fieldingSide.includes(b.member_id)) out.push({ code: "not_in_lineup", side, member_id: b.member_id });
  }
  return out;
}

export type ResultLine =
  | { kind: "none" }
  | { kind: "no_result" }
  | { kind: "tie" }
  | { kind: "wickets"; winner: Side; by: number }
  | { kind: "runs"; winner: Side; by: number }
  | { kind: "super_over"; winner: Side }
  | { kind: "decided"; winner: Side; by: Decision["by"] };

/** Spec 031: how an Organizer decided a tied or unfinished knockout match. */
export interface Decision {
  by: "BOWL_OUT" | "TOSS" | "ORGANIZER";
  winner: Side;
  reason?: string;
}

/** The Organizer's decision saved on a match payload, if any. */
export function decisionFrom(payload: Record<string, unknown> | null | undefined): Decision | null {
  const by = String(payload?.decided_by ?? "").toUpperCase();
  const winner = String(payload?.decided_winner ?? "").toUpperCase();
  if ((by !== "BOWL_OUT" && by !== "TOSS" && by !== "ORGANIZER") || (winner !== "A" && winner !== "B")) return null;
  return { by, winner, reason: String(payload?.decided_reason ?? "") };
}

/** Winner of a super over (two one-over innings); null while it goes on, "tie" if level. */
export function superOverWinner(
  so: { side: Side; runs: number; wickets: number; overs: string }[],
  completed: boolean,
): Side | "tie" | null {
  if (so.length < 2) return null;
  const [first, second] = so;
  if (second.runs > first.runs) return second.side;
  const [o, b] = second.overs.split(".").map(Number);
  const done = completed || second.wickets >= 2 || o * 6 + (b || 0) >= 6;
  if (!done) return null;
  return second.runs === first.runs ? "tie" : first.side;
}

/** Who won, from the two innings (the server works out the same line). */
export function deriveResult(
  innings: { side: Side; runs: number; wickets: number }[],
  opts: {
    allOut: Record<Side, number>;
    target?: number | null;
    noResult?: boolean;
    completed: boolean;
    superOver?: { side: Side; runs: number; wickets: number; overs: string }[];
    decision?: Decision | null;
  },
): ResultLine {
  const main = mainResult(innings, opts);
  if (main.kind === "wickets" || main.kind === "runs") return main;
  if (main.kind === "tie" && opts.superOver?.length) {
    const so = superOverWinner(opts.superOver, opts.completed);
    if (so === "A" || so === "B") return { kind: "super_over", winner: so };
  }
  if (opts.decision && (main.kind !== "none" || opts.completed)) {
    return { kind: "decided", winner: opts.decision.winner, by: opts.decision.by };
  }
  return main;
}

function mainResult(
  innings: { side: Side; runs: number; wickets: number }[],
  opts: { allOut: Record<Side, number>; target?: number | null; noResult?: boolean; completed: boolean },
): ResultLine {
  if (opts.noResult) return { kind: "no_result" };
  if (innings.length < 2) return { kind: "none" };
  const [first, second] = innings;
  const need = opts.target || first.runs + 1;
  if (second.runs >= need) {
    return { kind: "wickets", winner: second.side, by: Math.max(1, opts.allOut[second.side] - second.wickets) };
  }
  const chaseOver = opts.completed || second.wickets >= opts.allOut[second.side];
  if (!chaseOver) return { kind: "none" };
  if (second.runs === need - 1) return { kind: "tie" };
  return { kind: "runs", winner: first.side, by: need - 1 - second.runs };
}

export function emptyExtras(): Record<ExtraKey, number> {
  return { byes: 0, leg_byes: 0, wides: 0, no_balls: 0, penalties: 0 };
}

export function batRow(member_id: string): BatRow {
  return { member_id, runs: 0, balls: 0, fours: 0, sixes: 0, how_out: "did_not_bat", bowler_id: "", fielder_id: "" };
}

export function bowlRow(member_id: string): BowlRow {
  return { member_id, overs: "0.0", maidens: 0, runs: 0, wickets: 0, wides: 0, no_balls: 0 };
}

/** An innings from a saved payload; batters follow the lineup order, then anyone saved who is not in it. */
export function inningsFrom(saved: Record<string, unknown> | undefined, side: Side, lineup: string[]): Innings {
  const s = saved ?? {};
  const savedBat = Array.isArray(s.batting) ? (s.batting as Partial<BatRow>[]) : [];
  const byId = new Map(savedBat.map((b) => [String(b.member_id ?? ""), b]));
  const order = [...lineup, ...savedBat.map((b) => String(b.member_id ?? "")).filter((id) => id && !lineup.includes(id))];
  const batting = order.map((id) => {
    const b = byId.get(id);
    if (!b) return batRow(id);
    const how = HOW_OUT.includes(b.how_out as HowOut) ? (b.how_out as HowOut) : "not_out";
    return {
      member_id: id,
      runs: num(b.runs),
      balls: num(b.balls),
      fours: num(b.fours),
      sixes: num(b.sixes),
      how_out: how,
      bowler_id: String(b.bowler_id ?? ""),
      fielder_id: String(b.fielder_id ?? ""),
    };
  });
  const bowling = (Array.isArray(s.bowling) ? (s.bowling as Partial<BowlRow>[]) : []).map((b) => ({
    ...bowlRow(String(b.member_id ?? "")),
    overs: String(b.overs ?? "0.0"),
    maidens: num(b.maidens),
    runs: num(b.runs),
    wickets: num(b.wickets),
    wides: num(b.wides),
    no_balls: num(b.no_balls),
  }));
  const ex = (s.extras ?? {}) as Partial<Record<ExtraKey, number>>;
  const extras = emptyExtras();
  for (const k of EXTRAS) extras[k] = num(ex[k]);
  const falls = (Array.isArray(s.fall_of_wickets) ? (s.fall_of_wickets as Partial<FallRow>[]) : []).map((f) => ({
    score: num(f.score),
    over: String(f.over ?? "0.0"),
    batter_id: String(f.batter_id ?? ""),
  }));
  const text = (v: unknown) => (v === undefined || v === null ? "" : String(v));
  return {
    side,
    runs: text(s.runs),
    wickets: text(s.wickets),
    overs: text(s.overs),
    batting,
    bowling,
    extras,
    fall_of_wickets: falls,
  };
}

/** What goes to the server for one innings (FULL mode). Batters who did not bat and scored nothing are left out. */
export function inningsPayload(inn: Innings): Record<string, unknown> {
  const t = totals(inn);
  return {
    side: inn.side,
    runs: t.runs,
    wickets: t.wickets,
    overs: t.overs,
    batting: inn.batting
      .filter((b) => !(b.how_out === "did_not_bat" && b.runs === 0 && b.balls === 0))
      .map((b) => ({
        ...b,
        bowler_id: BOWLER_WICKETS.includes(b.how_out) ? b.bowler_id : "",
        fielder_id: NEEDS_FIELDER.includes(b.how_out) ? b.fielder_id : "",
      })),
    bowling: inn.bowling,
    extras: inn.extras,
    fall_of_wickets: inn.fall_of_wickets,
  };
}

/** One innings of a score that is typed by hand, as the form shows it. */
export interface TypedInnings {
  runs: string;
  wickets: string;
  overs: string;
  /** The Scorer says that this innings is over: all are out, or no over is left. */
  closed: boolean;
}
export interface TypedScore {
  /** Who bats first. null: nobody has said it yet. */
  first: Side | null;
  rows: Record<Side, TypedInnings>;
}
export interface InningsEntry {
  side: Side;
  runs: number;
  wickets: number;
  overs: string;
  closed?: true;
}

export const otherSide = (side: Side): Side => (side === "A" ? "B" : "A");
const hasBegun = (inn: { runs?: unknown; wickets?: unknown; overs?: unknown }) =>
  num(inn.runs) > 0 || num(inn.wickets) > 0 || balls(String(inn.overs ?? "")) > 0;

/** The typed innings of a saved score, for the form. An older save has the first side first, whoever batted. */
export function typedScore(payload: Record<string, unknown> | null | undefined): TypedScore {
  const saved = (Array.isArray(payload?.innings) ? (payload.innings as unknown[]) : []).filter(
    (i): i is Record<string, unknown> => Boolean(i) && ["A", "B"].includes(String((i as Record<string, unknown>).side)),
  );
  const row = (side: Side): TypedInnings => {
    const inn = saved.find((i) => i.side === side);
    if (!inn || !hasBegun(inn)) return { runs: "", wickets: "", overs: "", closed: Boolean(inn?.closed) };
    return { runs: String(num(inn.runs)), wickets: String(num(inn.wickets)), overs: String(inn.overs ?? ""), closed: Boolean(inn.closed) };
  };
  const first = saved.find(hasBegun)?.side as Side | undefined;
  return { first: first ?? null, rows: { A: row("A"), B: row("B") } };
}

/** What is sent of a typed score: in the order of batting, and without an innings that has not begun. */
export function inningsToSend({ first, rows }: TypedScore): InningsEntry[] {
  if (!first) return [];
  const entry = (side: Side): InningsEntry => ({
    side,
    runs: num(rows[side].runs),
    wickets: num(rows[side].wickets),
    overs: oversText(balls(rows[side].overs)),
  });
  const one = entry(first);
  const two = entry(otherSide(first));
  const closed = rows[two.side].closed;
  if (hasBegun(two) || closed) return [one, closed ? { ...two, closed } : two];
  return hasBegun(one) ? [one] : [];
}

const OWN_LINE =
  /^(.+ won by \d+ (runs?|wickets?)|(Match tied|No result)\b.*|.+ won the (bowl-out|toss)\b.*|.+ go through \(Organizer's decision.*)$/is;

/** Words of a person about the result. A line that the site wrote itself is worked out again each time. */
export function ownWords(text: unknown): string {
  const said = String(text ?? "").trim();
  return OWN_LINE.test(said) ? "" : said;
}

/** "+0.300", "-1.853", "–" for none. */
export function nrrText(nrr: number | null | undefined): string {
  if (nrr === null || nrr === undefined) return "–";
  return `${nrr > 0 ? "+" : ""}${nrr.toFixed(3)}`;
}

/** Runs per 100 balls, one decimal; "–" with no balls. */
export function strikeRate(runs: number, ballsFaced: number): string {
  return ballsFaced ? ((runs * 100) / ballsFaced).toFixed(1) : "–";
}

/** Runs per over, two decimals; "–" with no balls. */
export function economy(runs: number, overs: string): string {
  const b = balls(overs);
  return b ? ((runs * 6) / b).toFixed(2) : "–";
}

/** The message key and values for how a batter got out ("c X b Y"); names via `nameOf`. */
export function dismissal(
  row: Pick<BatRow, "how_out" | "bowler_id" | "fielder_id">,
  nameOf: (id: string) => string,
): { key: HowOut | "caught_and_bowled"; values: { bowler: string; fielder: string } } {
  const values = { bowler: row.bowler_id ? nameOf(row.bowler_id) : "", fielder: row.fielder_id ? nameOf(row.fielder_id) : "" };
  if (row.how_out === "caught" && row.fielder_id && row.fielder_id === row.bowler_id) {
    return { key: "caught_and_bowled", values };
  }
  return { key: row.how_out, values };
}
