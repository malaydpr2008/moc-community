import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";

import { finalRules, inningsAreOver, setsProblem, setsToAsk, setsWinner } from "./final-score.ts";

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
  assert.equal(inningsAreOver([], {}), false);
});

test("the winner has more sets", () => {
  assert.equal(setsWinner([{ a: 21, b: 3 }, { a: 1, b: 21 }, { a: 21, b: 19 }]), "A");
  assert.equal(setsWinner([{ a: 21, b: 3 }, { a: 1, b: 21 }]), "");
});
