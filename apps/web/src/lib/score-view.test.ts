import assert from "node:assert/strict";
import { test } from "node:test";

import type { MatchLive } from "@moc-community/api-client";

import { ahead, liveView, scoreDigits, scoreView, winnerFirst } from "./score-view.ts";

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

test("a score in digits only has the winner first", () => {
  assert.equal(scoreDigits({ sets: [{ a: 21, b: 13 }, { a: 21, b: 2 }], sets_won_a: 2, sets_won_b: 0 }, "A"), "21–13, 21–2");
  const innings = { innings: [{ side: "A", runs: 25, wickets: 3, overs: "2.0" }, { side: "B", runs: 26, wickets: 0, overs: "1.5" }] };
  assert.equal(scoreDigits(innings, "B"), "26/0 (1.5) – 25/3 (2.0)");
  assert.equal(scoreDigits({ innings: innings.innings.slice(0, 1) }, "A"), "25/3 (2.0)");
  assert.equal(scoreDigits({ score_a: 1, score_b: 3 }, "B"), "3–1");
  assert.equal(scoreDigits({ score_a: 2, score_b: 2 }, ""), "2–2");
  assert.equal(scoreDigits({ summary: "Checkmate" }, "A"), "");
});

test("a live answer is newer than the saved match", () => {
  const live = (more: object) => ({ version: "2", unchanged: false, ...more }) as MatchLive;
  const saved = { innings: [{ side: "A", runs: 85, wickets: 6, overs: "8.0" }, { side: "B", runs: 10, wickets: 0, overs: "1.0" }] };
  const second = live({ has_balls: true, innings: 2, batting_side: "B", runs: 24, wickets: 1, overs: "2.3" });
  assert.deepEqual(liveView(saved, second), {
    kind: "innings",
    sides: [{ runs: 85, wickets: 6, overs: "8.0" }, { runs: 24, wickets: 1, overs: "2.3" }],
  });
  const first = live({ has_balls: true, innings: 1, batting_side: "B", runs: 4, wickets: 0, overs: "0.2" });
  assert.deepEqual(liveView({}, first), { kind: "innings", sides: [null, { runs: 4, wickets: 0, overs: "0.2" }] });
  // Before the first ball, and for typed scores, the saved match counts.
  assert.deepEqual(liveView(saved, live({ has_balls: false, innings: 0 })), scoreView(saved));
  assert.deepEqual(liveView(saved, null), scoreView(saved));
  assert.equal(liveView({}, null), null);
});

test("a super over is a match of its own", () => {
  const saved = { innings: [{ side: "A", runs: 85, wickets: 6, overs: "8.0" }], super_over: [{ side: "B", runs: 12, wickets: 0, overs: "1.0" }] };
  const live = { version: "9", unchanged: false, has_balls: true, super_over: true, innings: 4, batting_side: "A", runs: 6, wickets: 1, overs: "0.3" } as MatchLive;
  assert.deepEqual(liveView(saved, live), { kind: "innings", sides: [{ runs: 6, wickets: 1, overs: "0.3" }, { runs: 12, wickets: 0, overs: "1.0" }] });
});

test("point by point: the sets that are over, and the one that is played", () => {
  const rally = { sets: [{ a: 25, b: 19 }, { a: 18, b: 25 }, { a: 7, b: 10 }], sets_won_a: 1, sets_won_b: 1, set: 3, a: 7, b: 10, match_over: false };
  assert.deepEqual(liveView({ rally_setup: {} }, { version: "5", unchanged: false, rally } as MatchLive), {
    kind: "sets",
    sets: [{ a: 25, b: 19 }, { a: 18, b: 25 }],
    won: [1, 1],
    set: 3,
    points: [7, 10],
    playing: true,
  });
});
