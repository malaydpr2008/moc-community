import assert from "node:assert/strict";
import { test } from "node:test";

import {
  BYE,
  cannotEndLevel,
  sideIn,
  sideName,
  clearSlot,
  groupChunks,
  lockProblems,
  pairs,
  place,
  revealOrder,
  smallGroups,
  swap,
  unplaced,
} from "./draw.ts";

test("pairs of first-round slots", () => {
  assert.deepEqual(pairs([null, null, null, null]), [
    [0, 1],
    [2, 3],
  ]);
});

test("placing moves an entry; BYE can repeat; clear and swap", () => {
  let slots = place([null, null, null, null], 0, "a");
  slots = place(slots, 3, "a");
  assert.deepEqual(slots, [null, null, null, "a"]);
  slots = place(place(slots, 0, BYE), 1, BYE);
  assert.deepEqual(slots, [BYE, BYE, null, "a"]);
  assert.deepEqual(clearSlot(slots, 1), [BYE, null, null, "a"]);
  assert.deepEqual(swap(slots, 0, 3), ["a", BYE, null, BYE]);
});

test("unplaced entries and what stops the lock", () => {
  const entries = [{ id: "a" }, { id: "b" }, { id: "c" }];
  assert.deepEqual(
    unplaced(entries, ["b", BYE, null, null]).map((e) => e.id),
    ["a", "c"],
  );
  assert.deepEqual(lockProblems([BYE, BYE, "a", null], true), {
    empty: 1,
    twoByes: [1],
  });
  assert.deepEqual(lockProblems(["a", "b"], false), { empty: 0, twoByes: [] });
});

test("reveal order follows the drawn order, only for new slots", () => {
  const before = ["x", null, null, null];
  const after = ["x", "c", BYE, "a"];
  assert.deepEqual(revealOrder(before, after, ["a", "c"]), [3, 1, 2]);
});

test("group chunks and groups too small to lock", () => {
  const slots = ["a", "b", null, null, "c", null, null, null];
  const groups = groupChunks(slots, 4);
  assert.deepEqual(
    groups.map((g) => [g.letter, g.indexes]),
    [
      ["A", [0, 1, 2, 3]],
      ["B", [4, 5, 6, 7]],
    ],
  );
  assert.deepEqual(smallGroups(slots, 4, 2), ["B"]);
  assert.deepEqual(groupChunks(slots, 0), []);
});

test("a knockout match cannot end level, a match in a group can", () => {
  assert.equal(cannotEndLevel({ category_format: "KNOCKOUT", stage: "" }), true);
  assert.equal(cannotEndLevel({ category_format: "GROUPS_KNOCKOUT", stage: "KNOCKOUT" }), true);
  assert.equal(cannotEndLevel({ category_format: "GROUPS_KNOCKOUT", stage: "GROUP" }), false);
  assert.equal(cannotEndLevel({ category_format: "ROUND_ROBIN" }), false);
});

test("a side has its name in the language of the reader, and none while nobody is known", () => {
  const match = { side_a_name: "Reds", side_a_name_hi: "लाल", side_b_name: "Blues", side_b_name_hi: "" };
  assert.equal(sideIn("hi", match, "a"), "लाल");
  assert.equal(sideIn("en", match, "a"), "Reds");
  assert.equal(sideIn("hi", match, "b"), "Blues");
  assert.equal(sideIn("hi", { side_a_name: "B2" }, "a"), "समूह B · दूसरा स्थान");
  assert.equal(sideIn("en", { side_a_name: "TBD" }, "a"), "");
});

test("sideName shows group and place in words", () => {
  assert.equal(sideName("A1", "en"), "Group A · 1st place");
  assert.equal(sideName("B2", "hi"), "समूह B · दूसरा स्थान");
  assert.equal(sideName("Ravi", "en"), "Ravi");
  assert.equal(sideName("TBD", "hi"), "TBD");
  assert.equal(sideName("", "en"), "");
});
