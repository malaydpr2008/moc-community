import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";

import { computeClientScoreSummary } from "./events/templates.ts";
import { finalRules, inningsAreOver, setsProblem, setsToAsk, setsWinner, stillRunning } from "./final-score.ts";

interface Case {
  game: string;
  sets: [number, number][];
  problem: string;
}

// The same scores the server checks (spec 057 FR-021).
const file = new URL("../../../api/events/tests/fixtures/final_scores.json", import.meta.url);
const { games, cases } = JSON.parse(readFileSync(file, "utf-8")) as { games: Record<string, Record<string, unknown>>; cases: Case[] };

test("the phone and the server agree on what ends a match", () => {
  assert.ok(cases.length > 20);
  for (const c of cases) {
    const sets = c.sets.map(([a, b]) => ({ a, b }));
    assert.equal(setsProblem(sets, finalRules(games[c.game])), c.problem, `${c.game} ${JSON.stringify(c.sets)}`);
  }
});

test("another set is asked for only while nobody has won", () => {
  const three = finalRules({ best_of: 3 });
  assert.equal(setsToAsk([], three), 2);
  assert.equal(setsToAsk([{ a: 21, b: 3 }, null], three), 2);
  assert.equal(setsToAsk([{ a: 21, b: 3 }, { a: 21, b: 3 }], three), 2);
  assert.equal(setsToAsk([{ a: 21, b: 3 }, { a: 3, b: 21 }], three), 3);
  assert.equal(setsToAsk([], finalRules({ best_of: 1 })), 1);
  assert.equal(setsToAsk([{ a: 11, b: 3 }, { a: 11, b: 3 }, { a: 3, b: 11 }], finalRules({ best_of: 5 })), 4);
});

test("two typed innings are over when the second one is", () => {
  const over = (runs: number, wickets: number, overs: string) =>
    inningsAreOver([{ runs: 80, wickets: 4, overs: "10.0" }, { runs, wickets, overs }], { players_per_team: 8, overs_per_side: 10 });
  assert.equal(over(81, 2, "7.3"), true);
  assert.equal(over(60, 7, "8.0"), true);
  assert.equal(over(80, 3, "10.0"), true);
  assert.equal(over(80, 3, "9.5"), false);
  // A side with fewer players is all out earlier: the Scorer says so.
  const said = { runs: 60, wickets: 5, overs: "8.0", closed: true };
  assert.equal(inningsAreOver([{ runs: 80, wickets: 4, overs: "10.0" }, said], { overs_per_side: 10 }), true);
  assert.equal(inningsAreOver([], {}), false);
});

test("a typed innings score names nobody while they still play, in either order of batting", () => {
  const score = (innings: object[], goesOn: boolean, more: object = {}) =>
    computeClientScoreSummary("CRICKET_INNINGS", { players_per_team: 11, overs_per_side: 10 }, { innings, ...more }, "Reds", "Blues", goesOn);
  const blues = { side: "B", runs: 80, wickets: 4, overs: "10.0" };
  const reds = (runs: number, wickets: number, overs: string) => ({ side: "A", runs, wickets, overs });
  assert.equal(score([blues, reds(30, 2, "4.0")], true).winnerSide, "");
  assert.equal(score([blues, reds(30, 2, "4.0")], true).summary, "Blues 80/4 (10.0) vs Reds 30/2 (4.0)");
  assert.equal(score([blues, reds(81, 2, "7.4")], true).winnerSide, "A");
  assert.equal(score([blues, reds(60, 6, "10.0")], true).winnerSide, "B");
  assert.equal(score([blues, reds(80, 6, "10.0")], true).isDraw, true);
  // Finished by an event admin before the overs were bowled.
  assert.equal(score([blues, reds(30, 2, "4.0")], false).winnerSide, "B");
  // Own words stay; a line that the site wrote for an older score does not.
  assert.equal(score([blues, reds(60, 6, "10.0")], true, { result_text: "Rain" }).summary, "Rain");
  assert.equal(score([blues, reds(60, 6, "10.0")], true, { result_text: "Reds won by 5 runs" }).summary, "Blues 80/4 (10.0) vs Reds 60/6 (10.0)");
});

test("whoever is ahead has not won while the match goes on", () => {
  const sets = (rows: [number, number][], goesOn: boolean) =>
    computeClientScoreSummary("SETS_POINTS", { best_of: 3, points_to_win: 21 }, { sets: rows.map(([a, b]) => ({ a, b })) }, "Reds", "Blues", goesOn);
  assert.equal(sets([[21, 15]], true).winnerSide, "");
  assert.equal(sets([[21, 15], [4, 9]], true).winnerSide, "");
  assert.equal(sets([[21, 15], [15, 21]], true).isDraw, false);
  // The rules say who won, before anybody taps "Finish".
  assert.equal(sets([[21, 15], [21, 9]], true).winnerSide, "A");
  // An event admin ends it here.
  assert.equal(sets([[21, 15]], false).winnerSide, "A");
  assert.equal(sets([[21, 15], [15, 21]], false).isDraw, true);
  const points = (a: number, b: number, goesOn: boolean, higher = true) =>
    computeClientScoreSummary("GENERIC_SCORE", { higher_is_better: higher }, { score_a: a, score_b: b }, "Reds", "Blues", goesOn);
  assert.equal(points(2, 1, true).winnerSide, "");
  assert.equal(points(0, 0, true).isDraw, false);
  assert.equal(points(2, 1, false).winnerSide, "A");
  assert.equal(points(2, 1, false, false).winnerSide, "B");
  assert.equal(points(1, 1, false).isDraw, true);
});

test("the winner has more sets", () => {
  assert.equal(setsWinner([{ a: 21, b: 3 }, { a: 1, b: 21 }, { a: 21, b: 19 }]), "A");
  assert.equal(setsWinner([{ a: 21, b: 3 }, { a: 1, b: 21 }]), "");
});

test("the set that is being played belongs to nobody yet", () => {
  const rules = finalRules({ best_of: 3, points_to_win: 25 });
  assert.equal(stillRunning([], rules), false);
  assert.equal(stillRunning([{ a: 21, b: 19 }], rules), true);
  assert.equal(stillRunning([{ a: 21, b: 19 }, { a: 25, b: 3 }], rules), false);
  assert.equal(stillRunning([{ a: 25, b: 19 }, { a: 3, b: 25 }, { a: 15, b: 3 }], rules), false);
  const score = (sets: { a: number; b: number }[], goesOn: boolean) =>
    computeClientScoreSummary("SETS_POINTS", { points_to_win: 25 }, { sets }, "A", "B", goesOn).summary;
  assert.equal(score([{ a: 25, b: 19 }, { a: 1, b: 0 }], true), "1–0 (25-19, 1-0)");
  assert.equal(score([{ a: 25, b: 19 }, { a: 1, b: 0 }], false), "2–0 (25-19, 1-0)");
});
