import assert from "node:assert/strict";
import { test } from "node:test";

import { ahead, scoreView, winnerFirst } from "./score-view.ts";

test("typed sets: whose points, and which set is being played", () => {
  const score = scoreView({ sets: [{ a: 25, b: 20 }, { a: 3, b: 7 }], sets_won_a: 1, sets_won_b: 0 });
  assert.deepEqual(score, { kind: "sets", sets: [{ a: 25, b: 20 }, { a: 3, b: 7 }], won: [1, 0], set: 2, points: [3, 7], playing: true });
  assert.equal(ahead(score!), "A");
  const over = scoreView({ sets: [{ a: 25, b: 0 }, { a: 25, b: 0 }], sets_won_a: 2, sets_won_b: 0 });
  assert.equal(over?.kind === "sets" && over.playing, false);
  const next = scoreView({ sets: [{ a: 25, b: 20 }, { a: 0, b: 0 }], sets_won_a: 1, sets_won_b: 0 });
  assert.deepEqual(next?.kind === "sets" && [next.set, next.points, next.playing], [2, [0, 0], true]);
});

test("point by point the live block says what is being played", () => {
  const p = { rally_setup: {}, sets: [{ a: 25, b: 20 }], sets_won_a: 1, sets_won_b: 0, live: { set: 2, a: 0, b: 0, match_over: false } };
  const score = scoreView(p);
  assert.deepEqual(score?.kind === "sets" && [score.set, score.points, score.playing], [2, [0, 0], true]);
  assert.equal(scoreView({ rally_setup: {}, sets: [], live: { set: 1, a: 0, b: 0 } }), null);
});

test("innings, plain points and nothing yet", () => {
  const innings = scoreView({ innings: [{ side: "B", runs: 61, wickets: 2, overs: "6.3" }, { side: "A", runs: 0, wickets: 0, overs: "0.0" }] });
  assert.deepEqual(innings, { kind: "innings", sides: [null, { runs: 61, wickets: 2, overs: "6.3" }] });
  assert.deepEqual(scoreView({ score_a: 0, score_b: 2 }), { kind: "points", points: [0, 2] });
  for (const none of [null, {}, { sets: [{ a: 0, b: 0 }] }, { summary: "Rain" }, { innings: [] }]) assert.equal(scoreView(none), null);
});

test("a result is told from the side of the winner", () => {
  const p = { sets: [{ a: 25, b: 20 }, { a: 18, b: 25 }, { a: 9, b: 15 }], sets_won_a: 1, sets_won_b: 2 };
  assert.deepEqual(winnerFirst(p, "B"), { a: 2, b: 1, points: "20–25, 25–18, 15–9" });
  assert.equal(winnerFirst(p, "A"), null);
  assert.equal(winnerFirst({ summary: "Rain" }, "A"), null);
});
