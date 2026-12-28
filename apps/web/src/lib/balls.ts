/**
 * Spec 031 Part B: ball by ball for the "Cricket innings" result style, on the phone. The same rules as the server
 * (api `events/services/balls.py`); both replay the scripted matches in
 * `apps/api/events/tests/fixtures/cricket_scripts.json` in their tests.
 *
 * The balls live in the match's `score_payload` (`balls`, `ball_setup`) and save through the
 * usual match outbox, so they are kept offline and synced in order.
 */

export type Side = "A" | "B";
export type Extra = "" | "wide" | "no_ball" | "bye" | "leg_bye";
export type BallHow =
  | ""
  | "bowled"
  | "caught"
  | "lbw"
  | "run_out"
  | "stumped"
  | "hit_wicket"
  | "retired_hurt"
  | "retired_out";

export interface Ball {
  id: string;
  /** 1 and 2: the match; 3 and 4: the super over (spec 031). */
  inn: 1 | 2 | 3 | 4;
  kind: "ball" | "retire";
  striker: string;
  non_striker: string;
  bowler: string;
  /** Runs off the bat (0 on a wide, bye or leg bye). */
  runs: number;
  extra: Extra;
  /** Wide: runs run beyond the one for the wide. No-ball: byes run. Bye / leg bye: the runs. */
  extra_runs: number;
  out: string;
  how: BallHow;
  fielder: string;
}

export interface BallSetup {
  first: Side;
  /** Innings the Scorer ended early (say a side with no one left to bat). */
  closed: number[];
  /** The Scorer started a super over after a tie. */
  super_over?: boolean;
}

export type TossDecision = "BAT" | "BOWL";
export interface Toss {
  winner: Side;
  decision: TossDecision;
}

/** Who bats first after the toss. */
export function firstAfterToss(toss: Toss): Side {
  if (toss.decision === "BAT") return toss.winner;
  return toss.winner === "A" ? "B" : "A";
}

/** The toss saved with the score, or null when it wasn't recorded in full. */
export function tossFrom(payload: Record<string, unknown> | null | undefined): Toss | null {
  const winner = payload?.toss_winner;
  const decision = payload?.toss_decision;
  if ((winner !== "A" && winner !== "B") || (decision !== "BAT" && decision !== "BOWL")) return null;
  return { winner, decision };
}

export const BOWLER_WICKETS: readonly string[] = ["bowled", "caught", "lbw", "stumped", "hit_wicket"];
export const OUT_HOW: readonly string[] = [...BOWLER_WICKETS, "run_out", "retired_out"];
export const NEEDS_FIELDER: readonly string[] = ["caught", "run_out", "stumped"];

export interface BatLine {
  member_id: string;
  runs: number;
  balls: number;
  fours: number;
  sixes: number;
  how_out: string;
  fielder_id: string;
  fielder_name: string;
  bowler_id: string;
}
export interface BowlLine {
  member_id: string;
  overs: string;
  maidens: number;
  runs: number;
  wickets: number;
  wides: number;
  no_balls: number;
}
export interface Card {
  side: Side;
  runs: number;
  wickets: number;
  overs: string;
  batting: BatLine[];
  bowling: BowlLine[];
  extras: { byes: number; leg_byes: number; wides: number; no_balls: number; penalties: number };
  fall_of_wickets: { score: number; over: string; batter_id: string }[];
}
export interface Live {
  innings: 1 | 2 | 3 | 4;
  batting_side: Side;
  striker: string;
  non_striker: string;
  bowler: string;
  this_over: string[];
  legal_balls: number;
  complete: boolean;
  target?: number;
  need_runs?: number;
  balls_left?: number;
  match_over: boolean;
}

export function oversText(count: number): string {
  return `${Math.floor(count / 6)}.${count % 6}`;
}

/** How a ball shows in "this over": 0, 4, Wd, Wd+1, Nb+4, B2, Lb1, and W for a wicket. */
export function ballLabel(b: Ball): string {
  let text: string;
  if (b.extra === "wide") text = "Wd" + (b.extra_runs ? `+${b.extra_runs}` : "");
  else if (b.extra === "no_ball") {
    const more = b.runs + b.extra_runs;
    text = "Nb" + (more ? `+${more}` : "");
  } else if (b.extra === "bye") text = `B${b.extra_runs}`;
  else if (b.extra === "leg_bye") text = `Lb${b.extra_runs}`;
  else text = String(b.runs);
  return text + (b.out && OUT_HOW.includes(b.how) ? "W" : "");
}

function innings(
  rows: Ball[],
  side: Side,
  opts: { overLimit: number; allOut: number; target: number | null },
): { card: Card; live: Omit<Live, "innings" | "batting_side" | "match_over"> } {
  const order: string[] = [];
  const bat = new Map<string, BatLine>();
  const bowlOrder: string[] = [];
  const bowl = new Map<string, BowlLine & { balls: number }>();
  const overs = new Map<number, { bowler: string; charged: number; legal: number }>();
  const extras = { byes: 0, leg_byes: 0, wides: 0, no_balls: 0, penalties: 0 };
  const falls: Card["fall_of_wickets"] = [];
  let runs = 0;
  let wickets = 0;
  let legal = 0;
  let striker = "";
  let nonStriker = "";
  let bowler = "";
  let thisOver: string[] = [];
  let overDone = false;

  const batter = (id: string): BatLine => {
    let row = bat.get(id);
    if (!row) {
      row = { member_id: id, runs: 0, balls: 0, fours: 0, sixes: 0, how_out: "not_out", fielder_id: "", fielder_name: "", bowler_id: "" };
      bat.set(id, row);
      order.push(id);
    } else if (row.how_out === "retired_hurt") row.how_out = "not_out"; // Back after retiring hurt.
    return row;
  };

  for (const b of rows) {
    if (b.kind === "retire") {
      // Somebody who came in and has not faced a ball yet stays there all the same.
      striker = b.striker || striker;
      nonStriker = b.non_striker || nonStriker;
      for (const there of [striker, nonStriker]) if (there) batter(there);
      const row = batter(b.out);
      row.how_out = b.how;
      if (b.how === "retired_out") {
        wickets += 1;
        falls.push({ score: runs, over: oversText(legal), batter_id: b.out });
      }
      if (striker === b.out) striker = "";
      if (nonStriker === b.out) nonStriker = "";
      continue;
    }
    if (overDone) {
      thisOver = [];
      overDone = false;
    }
    const sRow = batter(b.striker);
    batter(b.non_striker);
    if (!bowl.has(b.bowler)) {
      bowl.set(b.bowler, { member_id: b.bowler, overs: "0.0", balls: 0, maidens: 0, runs: 0, wickets: 0, wides: 0, no_balls: 0 });
      bowlOrder.push(b.bowler);
    }
    const wRow = bowl.get(b.bowler)!;
    const overKey = Math.floor(legal / 6);
    if (!overs.has(overKey)) overs.set(overKey, { bowler: b.bowler, charged: 0, legal: 0 });
    const over = overs.get(overKey)!;
    if (over.bowler !== b.bowler) over.bowler = ""; // Two bowlers shared this over: it is nobody's maiden.
    const { extra, runs: batRuns, extra_runs: more } = b;
    const isLegal = extra !== "wide" && extra !== "no_ball";
    let charged: number;
    let ran: number;
    if (extra === "wide") {
      extras.wides += 1 + more;
      charged = 1 + more;
      wRow.wides += 1;
      ran = more;
    } else if (extra === "no_ball") {
      extras.no_balls += 1;
      extras.byes += more;
      charged = 1 + batRuns;
      wRow.no_balls += 1;
      ran = batRuns + more;
    } else if (extra === "bye" || extra === "leg_bye") {
      if (extra === "bye") extras.byes += more;
      else extras.leg_byes += more;
      charged = 0;
      ran = more;
    } else {
      charged = batRuns;
      ran = batRuns;
    }
    if (extra === "" || extra === "no_ball") {
      sRow.runs += batRuns;
      if (batRuns === 4) sRow.fours += 1;
      if (batRuns === 6) sRow.sixes += 1;
    }
    if (extra !== "wide") sRow.balls += 1;
    runs += charged + (extra === "bye" || extra === "leg_bye" || extra === "no_ball" ? more : 0);
    wRow.runs += charged;
    over.charged += charged;
    if (isLegal) {
      legal += 1;
      wRow.balls += 1;
      over.legal += 1;
    }
    striker = b.striker;
    nonStriker = b.non_striker;
    bowler = b.bowler;
    if (ran % 2 === 1) [striker, nonStriker] = [nonStriker, striker];
    if (b.out) {
      const row = bat.get(b.out)!;
      row.how_out = b.how;
      if (NEEDS_FIELDER.includes(b.how)) row.fielder_id = b.fielder;
      if (BOWLER_WICKETS.includes(b.how)) {
        row.bowler_id = b.bowler;
        wRow.wickets += 1;
      }
      wickets += 1;
      falls.push({ score: runs, over: oversText(legal), batter_id: b.out });
      if (striker === b.out) striker = "";
      if (nonStriker === b.out) nonStriker = "";
    }
    thisOver.push(ballLabel(b));
    if (isLegal && legal % 6 === 0) {
      [striker, nonStriker] = [nonStriker, striker];
      bowler = "";
      overDone = true;
    }
  }
  for (const o of overs.values()) if (o.legal === 6 && o.charged === 0 && o.bowler) bowl.get(o.bowler)!.maidens += 1;

  const chased = opts.target !== null && runs >= opts.target;
  const complete = wickets >= opts.allOut || legal >= opts.overLimit * 6 || chased;
  return {
    card: {
      side,
      runs,
      wickets,
      overs: oversText(legal),
      batting: order.map((id) => bat.get(id)!),
      bowling: bowlOrder.map((id) => {
        const r = bowl.get(id)!;
        return { member_id: r.member_id, overs: oversText(r.balls), maidens: r.maidens, runs: r.runs, wickets: r.wickets, wides: r.wides, no_balls: r.no_balls };
      }),
      extras,
      fall_of_wickets: falls,
    },
    live: { striker, non_striker: nonStriker, bowler, this_over: thisOver, legal_balls: legal, complete },
  };
}

/** The innings cards (spec 018 shape) and the live block, from the balls. */
export function replay(
  rows: Ball[],
  setup: BallSetup,
  opts: { overLimit: number; allOut: Record<Side, number>; target?: number | null },
): { innings: Card[]; super_over: Card[]; live: Live } {
  const first = setup.first;
  const second: Side = first === "A" ? "B" : "A";
  const closed = new Set(setup.closed ?? []);
  const one = innings(
    rows.filter((b) => b.inn === 1),
    first,
    { overLimit: opts.overLimit, allOut: opts.allOut[first], target: null },
  );
  one.live.complete = one.live.complete || closed.has(1);
  const cards = [one.card];
  let current: 1 | 2 | 3 | 4 = 1;
  let live = one.live;
  const need = opts.target || one.card.runs + 1;
  const twoRows = rows.filter((b) => b.inn === 2);
  if (twoRows.length > 0 || one.live.complete) {
    const two = innings(twoRows, second, { overLimit: opts.overLimit, allOut: opts.allOut[second], target: need });
    two.live.complete = two.live.complete || closed.has(2);
    if (twoRows.length > 0) cards.push(two.card);
    current = 2;
    live = two.live;
  }
  let batting: Side = current === 1 ? first : second;
  const superOver: Card[] = [];
  let soNeed = 0;
  if (setup.super_over || rows.some((b) => b.inn >= 3)) {
    // The side that batted second bats first in the super over; two wickets end it.
    const threeRows = rows.filter((b) => b.inn === 3);
    const three = innings(threeRows, second, { overLimit: 1, allOut: Math.min(2, opts.allOut[second]), target: null });
    three.live.complete = three.live.complete || closed.has(3);
    superOver.push(three.card);
    current = 3;
    live = three.live;
    batting = second;
    const fourRows = rows.filter((b) => b.inn === 4);
    if (fourRows.length > 0 || three.live.complete) {
      soNeed = three.card.runs + 1;
      const four = innings(fourRows, first, { overLimit: 1, allOut: Math.min(2, opts.allOut[first]), target: soNeed });
      four.live.complete = four.live.complete || closed.has(4);
      if (fourRows.length > 0) superOver.push(four.card);
      current = 4;
      live = four.live;
      batting = first;
    }
  }
  const block: Live = { innings: current, batting_side: batting, ...live, match_over: false };
  if (current === 2 || current === 4) {
    const chaseNeed = current === 2 ? need : soNeed;
    const chased = current === 2 ? cards[1] : superOver[1];
    block.target = chaseNeed;
    block.need_runs = Math.max(0, chaseNeed - (chased ? chased.runs : 0));
    block.balls_left = Math.max(0, (current === 2 ? opts.overLimit : 1) * 6 - live.legal_balls);
  }
  block.match_over = (current === 2 || current === 4) && live.complete;
  // Same key order as the server's block, so the two compare equal.
  const { match_over, ...rest } = block;
  return { innings: cards, super_over: superOver, live: { ...rest, match_over } };
}

/** Batters of a side who may come in now: in the XI, not out, not at the crease. */
export function nextBatters(xi: string[], card: Card | undefined, atCrease: string[]): string[] {
  const done = new Map((card?.batting ?? []).map((b) => [b.member_id, b.how_out]));
  return xi.filter((id) => !atCrease.includes(id) && (!done.has(id) || done.get(id) === "retired_hurt"));
}

const WAYS_OUT: BallHow[] = ["bowled", "caught", "lbw", "run_out", "stumped", "hit_wicket"];

/** The ways out that the laws allow on such a ball. */
export function waysOut(extra: Extra): BallHow[] {
  if (extra === "wide") return ["stumped", "run_out", "hit_wicket"];
  return extra === "" ? WAYS_OUT : ["run_out"];
}

export interface StepBack {
  what: "super_over" | "innings" | "ball";
  balls: Ball[];
  setup: BallSetup;
}

/** The last thing the Scorer did, taken back: a super over that was begun, an innings that was ended, or a ball. */
export function stepBack(rows: Ball[], setup: BallSetup): StepBack | null {
  const inn = rows.at(-1)?.inn ?? 1;
  const ended = Math.max(0, ...setup.closed);
  if (setup.super_over && inn < 3 && ended < 3) {
    return { what: "super_over", balls: rows, setup: { first: setup.first, closed: setup.closed } };
  }
  if (ended >= inn) return { what: "innings", balls: rows, setup: { ...setup, closed: setup.closed.filter((i) => i !== ended) } };
  return rows.length > 0 ? { what: "ball", balls: rows.slice(0, -1), setup } : null;
}

/** After a run out nobody can tell from the ball who faces next: the two may have crossed. */
export function asksWhoFaces(rows: Ball[], live: Pick<Live, "innings" | "complete">): string {
  const last = rows.at(-1);
  const asks = last?.kind === "ball" && last.how === "run_out" && last.inn === live.innings && !live.complete;
  return asks ? last.id : "";
}

/** Random id for a ball, made on the phone. */
export function ballId(): string {
  if (typeof crypto !== "undefined" && "randomUUID" in crypto) return crypto.randomUUID();
  return `b-${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 10)}`;
}

/** The balls and setup saved in a match payload; anything unknown is dropped. */
export function ballsFrom(payload: Record<string, unknown> | null | undefined): { balls: Ball[]; setup: BallSetup | null } {
  const p = payload ?? {};
  const list = Array.isArray(p.balls) ? (p.balls as Ball[]) : [];
  const raw = (p.ball_setup ?? null) as Partial<BallSetup> | null;
  const setup = raw
    ? ({
        first: raw.first === "B" ? "B" : "A",
        closed: Array.isArray(raw.closed) ? raw.closed : [],
        ...(raw.super_over ? { super_over: true } : {}),
      } as BallSetup)
    : null;
  return { balls: list, setup };
}

/**
 * Spec 031 T040: match lists leave the ball list out (`balls_omitted` says how many). When such a
 * copy arrives, the phone keeps its own balls for the same version, so a slim copy never
 * replaces the full score the Scorer is working from.
 */
export function withLocalBalls<T extends { version?: number | null; score_payload?: unknown }>(
  incoming: T,
  local: T | undefined,
): T {
  const p = (incoming.score_payload ?? null) as Record<string, unknown> | null;
  // The balls of an innings game, or the points of a game in sets (spec 032): never both.
  const key = p?.balls_omitted ? "balls" : p?.points_omitted ? "points" : null;
  if (!p || !key) return incoming;
  const lp = (local?.score_payload ?? null) as Record<string, unknown> | null;
  if (!local || !lp || !Array.isArray(lp[key])) return incoming;
  if ((local.version ?? 0) < (incoming.version ?? 0)) return incoming;
  if ((local.version ?? 0) > (incoming.version ?? 0)) return local;
  const rest: Record<string, unknown> = { ...p, [key]: lp[key] };
  delete rest[`${key}_omitted`];
  return { ...incoming, score_payload: rest };
}

/** True when this copy of a match has its balls (or points) left out and must be fetched before scoring. */
export function ballsLeftOut(payload: Record<string, unknown> | null | undefined): boolean {
  return ["balls", "points"].some((key) => {
    const list = payload?.[key];
    return Boolean(payload?.[`${key}_omitted`]) && !(Array.isArray(list) && list.length > 0);
  });
}
