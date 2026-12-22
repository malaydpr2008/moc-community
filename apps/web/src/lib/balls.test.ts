import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";

import { ballLabel, nextBatters, replay, type Ball, type BallSetup, type Card, type Side } from "./balls.ts";

interface Script {
  name: string;
  setup: BallSetup;
  over_limit: number;
  all_out: Record<Side, number>;
  balls: Ball[];
  expect: { innings: unknown[]; live: unknown };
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
