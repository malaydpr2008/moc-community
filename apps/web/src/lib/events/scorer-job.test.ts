import assert from "node:assert/strict";
import { test } from "node:test";

import { matchesFor, scorerProblem } from "./scorer-job.ts";

const match = (game: string, side_a: string, side_b: string, place = "") => ({
  game, game_hi: "", group: "Women", group_hi: "महिला", place, place_hi: "", side_a, side_b,
});
const FREE = [match("Net game", "Asha", "Bela", "Court 1"), match("Board game", "Chitra", "Asha", "Hall")];

test("a match is found by game, group, player or place, in both scripts", () => {
  assert.equal(matchesFor(FREE, "").shown.length, 2);
  assert.equal(matchesFor(FREE, "asha").shown.length, 2);
  assert.deepEqual(matchesFor(FREE, "asha hall").shown, [FREE[1]]);
  assert.equal(matchesFor(FREE, "महिला net").shown.length, 1);
  assert.equal(matchesFor(FREE, "nobody").shown.length, 0);
});

test("a long list says how many are not shown", () => {
  const { shown, more } = matchesFor(FREE, "", 1);
  assert.deepEqual([shown.length, more], [1, 1]);
});

test("each refusal has its own words", () => {
  assert.equal(scorerProblem(0, ""), "offline");
  assert.equal(scorerProblem(409, "scores_other"), "scores_other");
  assert.equal(scorerProblem(403, undefined), "denied");
  assert.equal(scorerProblem(500, "odd"), "failed");
});
