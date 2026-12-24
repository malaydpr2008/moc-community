import assert from "node:assert/strict";
import { test } from "node:test";

import { cameFrom, roundNumbers } from "./came-from.ts";

const semi = (n: number) => ({
  id: `s${n}`,
  category_id: "c",
  stage: "KNOCKOUT",
  round_label: "Semi-final",
  round_label_hi: "सेमीफ़ाइनल",
  bracket_position: n,
  next_match_id: "f",
  next_match_slot: n === 1 ? "A" : "B",
});
const draw = [semi(1), semi(2), { id: "f", category_id: "c", stage: "KNOCKOUT", round_label: "Final", bracket_position: 1 }, { id: "t", category_id: "c", stage: "THIRD", round_label: "Third place", bracket_position: 2 }];

test("the final waits for the winners, and the match for the third place for the losers", () => {
  const from = cameFrom(draw);
  assert.deepEqual(from.get("f")?.map((x) => [x?.who, x?.round, x?.number]), [["winner", "Semi-final", 1], ["winner", "Semi-final", 2]]);
  assert.deepEqual(from.get("t")?.map((x) => x?.who), ["loser", "loser"]);
  assert.equal(from.get("s1"), undefined);
});

test("only rounds with more than one match have numbers, and never the matches of a group", () => {
  const group = { id: "g", category_id: "c", stage: "GROUP", round_label: "Group A", bracket_position: 1 };
  assert.deepEqual([...roundNumbers([...draw, group])], [["s1", 1], ["s2", 2]]);
});
