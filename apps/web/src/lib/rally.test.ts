import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";

import { ballsLeftOut, withLocalBalls } from "./balls.ts";
import { rallyFrom, rallyLiveFrom, replayRally, rulesFrom, usesRally, type RallyPoint, type RallySetup, type Side } from "./rally.ts";

interface Script {
  name: string;
  setup: RallySetup;
  points: string;
  undo?: number;
  expect: { sets: number[][]; sets_won: number[]; summary: string; live: unknown };
}

// The same scripted matches the server replays (spec 032 T044).
const file = new URL("../../../api/events/tests/fixtures/rally_scripts.json", import.meta.url);
const scripts = (JSON.parse(readFileSync(file, "utf-8")) as { scripts: Script[] }).scripts;

/** "A24 B2": 24 points for side A, then 2 for side B. */
const points = (text: string, undo = 0): RallyPoint[] => {
  const sides = text.split(" ").filter(Boolean).flatMap((run) => Array.from({ length: Number(run.slice(1)) }, () => run[0] as Side));
  return sides.slice(0, sides.length - undo).map((side, i) => ({ id: `p${i}`, side }));
};

for (const script of scripts) {
  test(`scripted match equals the hand count: ${script.name}`, () => {
    const out = replayRally(points(script.points, script.undo), script.setup);
    assert.deepEqual(out.sets.map((s) => [s.a, s.b]), script.expect.sets);
    assert.deepEqual([out.sets_won_a, out.sets_won_b], script.expect.sets_won);
    assert.equal(out.summary, script.expect.summary);
    assert.deepEqual(out.live, script.expect.live);
  });
}

test("a new match takes its rules from the game's settings", () => {
  assert.deepEqual(rulesFrom({}), { best_of: 3, points: 25, last_points: 15, win_by_two: true, cap: 0, serve_rule: "RALLY" });
  assert.equal(rulesFrom({ points_to_win: 21 }).cap, 30);
  assert.equal(rulesFrom({ points_to_win: 21, points_cap: 0 }).cap, 0);
  assert.equal(rulesFrom({ points_to_win: 21, allow_doubles: false }).cap, 0);
  assert.equal(rulesFrom({ points_to_win: 21 }).last_points, 21);
  assert.equal(rulesFrom({ points_to_win: 25, last_set_points: 25 }).last_points, 25);
  assert.equal(rulesFrom({ win_by_two: false }).win_by_two, false);
  assert.equal(rulesFrom({ points_to_win: 21 }).serve_rule, "RALLY_WINNER");
  assert.equal(rulesFrom({ points_to_win: 21, allow_doubles: false }).serve_rule, "RALLY");
  assert.equal(rulesFrom({ points_to_win: 11 }).serve_rule, "TWO_EACH");
  assert.equal(rulesFrom({ points_to_win: 11, serve_rule: "RALLY" }).serve_rule, "RALLY");
  assert.equal(rulesFrom({ points_to_win: 11, serve_rule: "coin" }).serve_rule, "TWO_EACH");
  // A match that began before there were such rules goes on as it began.
  assert.equal(rallyFrom({ rally_setup: { points: 11, best_of: 3 }, points: [] }).setup?.serve_rule, "RALLY");
});

test("the point-by-point screen is only for games that chose it, or matches already started", () => {
  const sets = { module_template_type: "SETS_POINTS" };
  assert.equal(usesRally(sets), false);
  assert.equal(usesRally({ ...sets, module_template_config: { rally_scoring: true } }), true);
  assert.equal(usesRally({ ...sets, score_payload: { rally_setup: {} } }), true);
  assert.equal(usesRally({ module_template_type: "GENERIC_SCORE", module_template_config: { rally_scoring: true } }), false);
  assert.equal(rallyFrom({ sets: [] }).setup, null);
});

test("a list copy never shortens the points kept on this phone", () => {
  const setup = scripts[0].setup;
  const mine = points("A3 B2");
  const slim = { version: 4, score_payload: { rally_setup: setup, points_omitted: 5, live: { a: 3, b: 2 } } };
  const kept = withLocalBalls(slim, { version: 4, score_payload: { rally_setup: setup, points: mine } } as never);
  const payload = kept.score_payload as Record<string, unknown>;
  assert.deepEqual(payload.points, mine);
  assert.equal("points_omitted" in payload, false);
  assert.equal(ballsLeftOut(slim.score_payload), true);
  assert.equal(ballsLeftOut(payload), false);
  assert.equal(withLocalBalls({ ...slim, version: 5 }, { version: 4, score_payload: { points: mine } } as never).version, 5);
  assert.equal(rallyLiveFrom(slim.score_payload)?.a, 3);
  assert.equal(rallyLiveFrom({ sets: [] }), null);
});
