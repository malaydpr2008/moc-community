import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";

import {
  asksWhoFaces,
  ballLabel,
  ballsLeftOut,
  firstAfterToss,
  nextBatters,
  replay,
  stepBack,
  tossFrom,
  waysOut,
  withLocalBalls,
  type Ball,
  type BallSetup,
  type Card,
  type Side,
} from "./balls.ts";

interface Script {
  name: string;
  setup: BallSetup;
  over_limit: number;
  all_out: Record<Side, number>;
  balls: Ball[];
  expect: { innings: unknown[]; super_over?: unknown[]; live: unknown };
}

// The same scripted matches the server replays (spec 031 SC-002).
const file = new URL("../../../api/events/tests/fixtures/cricket_scripts.json", import.meta.url);
const scripts = (JSON.parse(readFileSync(file, "utf-8")) as { scripts: Script[] }).scripts;

const compact = (c: Card) => ({
  side: c.side,
  runs: c.runs,
  wickets: c.wickets,
  overs: c.overs,
  extras: c.extras,
  batting: c.batting.map((b) => [b.member_id, b.runs, b.balls, b.fours, b.sixes, b.how_out, b.fielder_id, b.bowler_id]),
  bowling: c.bowling.map((b) => [b.member_id, b.overs, b.maidens, b.runs, b.wickets, b.wides, b.no_balls]),
  falls: c.fall_of_wickets.map((f) => [f.score, f.over, f.batter_id]),
});

for (const script of scripts) {
  test(`scripted match equals the hand count: ${script.name}`, () => {
    const out = replay(script.balls, script.setup, { overLimit: script.over_limit, allOut: script.all_out });
    assert.deepEqual(out.innings.map(compact), script.expect.innings);
    assert.deepEqual(out.super_over.map(compact), script.expect.super_over ?? []);
    assert.deepEqual(out.live, script.expect.live);
  });
}

test("ball labels for the over strip", () => {
  const base: Ball = {
    id: "x",
    inn: 1,
    kind: "ball",
    striker: "a1",
    non_striker: "a2",
    bowler: "b1",
    runs: 0,
    extra: "",
    extra_runs: 0,
    out: "",
    how: "",
    fielder: "",
  };
  assert.equal(ballLabel(base), "0");
  assert.equal(ballLabel({ ...base, extra: "wide", extra_runs: 2 }), "Wd+2");
  assert.equal(ballLabel({ ...base, extra: "no_ball", runs: 4 }), "Nb+4");
  assert.equal(ballLabel({ ...base, extra: "leg_bye", extra_runs: 1 }), "Lb1");
  assert.equal(ballLabel({ ...base, out: "a1", how: "bowled" }), "0W");
  assert.equal(ballLabel({ ...base, out: "a1", how: "retired_hurt" }), "0");
});

test("next batters skip those out and at the crease, but a retired-hurt batter may return", () => {
  const card = replay(scripts[1].balls.slice(0, 3), scripts[1].setup, {
    overLimit: scripts[1].over_limit,
    allOut: { A: 5, B: 10 },
  }).innings[0];
  assert.deepEqual(nextBatters(["a1", "a2", "a3", "a4"], card, ["a1"]), ["a2", "a4"]);
});

test("spec 031: a slim match copy never replaces the phone's balls", () => {
  type Copy = { version: number; score_payload: Record<string, unknown> };
  const balls = [{ id: "x1" }];
  const local: Copy = { version: 3, score_payload: { mode: "FULL", balls } };
  const slim: Copy = { version: 3, score_payload: { mode: "FULL", balls_omitted: 1 } };
  assert.deepEqual(withLocalBalls(slim, local).score_payload, { mode: "FULL", balls });
  assert.equal(withLocalBalls({ ...slim, version: 4 }, local).version, 4);
  assert.equal(ballsLeftOut(withLocalBalls({ ...slim, version: 4 }, local).score_payload as Record<string, unknown>), true);
  assert.equal(withLocalBalls({ ...slim, version: 2 }, local), local);
  const full: Copy = { version: 4, score_payload: { balls } };
  assert.equal(withLocalBalls(full, local), full);
});

test("spec 031: the toss decides who bats first, and a half-recorded toss is not shown", () => {
  assert.equal(firstAfterToss({ winner: "A", decision: "BAT" }), "A");
  assert.equal(firstAfterToss({ winner: "A", decision: "BOWL" }), "B");
  assert.equal(firstAfterToss({ winner: "B", decision: "BAT" }), "B");
  assert.equal(firstAfterToss({ winner: "B", decision: "BOWL" }), "A");
  assert.deepEqual(tossFrom({ toss_winner: "B", toss_decision: "BOWL" }), { winner: "B", decision: "BOWL" });
  assert.equal(tossFrom({ toss_winner: "B", toss_decision: "" }), null);
  assert.equal(tossFrom({ toss_winner: "", toss_decision: "BAT" }), null);
  assert.equal(tossFrom(null), null);
});

const one = (id: string, inn: Ball["inn"], more: Partial<Ball> = {}): Ball => ({
  id, inn, kind: "ball", striker: "a", non_striker: "b", bowler: "x", runs: 0, extra: "", extra_runs: 0, out: "", how: "", fielder: "", ...more,
});

test("a step back takes back the last thing that was done, whatever it was", () => {
  const first = [one("1", 1), one("2", 1)];
  assert.deepEqual(stepBack(first, { first: "A", closed: [] }), { what: "ball", balls: [first[0]], setup: { first: "A", closed: [] } });
  // The innings was ended by hand after its last ball: it is open again, and no ball is lost.
  assert.deepEqual(stepBack(first, { first: "A", closed: [1] }), { what: "innings", balls: first, setup: { first: "A", closed: [] } });
  // With a ball of the next innings, that ball goes first.
  const both = [...first, one("3", 2)];
  assert.deepEqual(stepBack(both, { first: "A", closed: [1] }), { what: "ball", balls: first, setup: { first: "A", closed: [1] } });
  // An innings may be ended before its first ball.
  assert.equal(stepBack(first, { first: "A", closed: [1, 2] })?.what, "innings");
  assert.deepEqual(stepBack(first, { first: "A", closed: [1, 2] })?.setup.closed, [1]);
  assert.equal(stepBack([], { first: "B", closed: [] }), null);
});

test("a super over that was begun by mistake goes first, then the innings before it", () => {
  const rows = [one("1", 1), one("2", 2)];
  const begun: BallSetup = { first: "A", closed: [1, 2], super_over: true };
  const back = stepBack(rows, begun);
  assert.deepEqual(back, { what: "super_over", balls: rows, setup: { first: "A", closed: [1, 2] } });
  assert.deepEqual(stepBack(back!.balls, back!.setup)?.setup.closed, [1]);
  assert.equal(stepBack([...rows, one("3", 3)], begun)?.what, "ball");
  assert.equal(stepBack(rows, { ...begun, closed: [1, 2, 3] })?.what, "innings");
});

test("only ways out that the laws allow on such a ball", () => {
  assert.equal(waysOut("").length, 6);
  assert.deepEqual(waysOut("wide"), ["stumped", "run_out", "hit_wicket"]);
  for (const extra of ["no_ball", "bye", "leg_bye"] as const) assert.deepEqual(waysOut(extra), ["run_out"]);
});

test("after a run out the Scorer is asked who faces the next ball", () => {
  const rows = [one("1", 1), one("2", 1, { out: "a", how: "run_out", runs: 1 })];
  assert.equal(asksWhoFaces(rows, { innings: 1, complete: false }), "2");
  assert.equal(asksWhoFaces(rows, { innings: 1, complete: true }), "");
  assert.equal(asksWhoFaces(rows, { innings: 2, complete: false }), "");
  assert.equal(asksWhoFaces([one("1", 1, { out: "a", how: "bowled" })], { innings: 1, complete: false }), "");
  assert.equal(asksWhoFaces([], { innings: 1, complete: false }), "");
});
