import assert from "node:assert/strict";
import { test } from "node:test";

import { changedFields, movePlayer, setMark, startFromSquad, togglePlayer } from "./lineup.ts";

const empty = { players: [], captain: "", keeper: "" };

test("togglePlayer adds up to the limit and clears marks on removal", () => {
  let l = togglePlayer(empty, "a", 2);
  l = togglePlayer(l, "b", 2);
  assert.deepEqual(togglePlayer(l, "c", 2).players, ["a", "b"]);
  l = setMark(l, "captain", "b");
  const out = togglePlayer(l, "b", 2);
  assert.deepEqual(out, { players: ["a"], captain: "", keeper: "" });
});

test("movePlayer changes the batting order and stops at the ends", () => {
  const l = { players: ["a", "b", "c"], captain: "", keeper: "" };
  assert.deepEqual(movePlayer(l, "c", -1).players, ["a", "c", "b"]);
  assert.deepEqual(movePlayer(l, "a", -1).players, ["a", "b", "c"]);
});

test("setMark only for picked players and toggles", () => {
  const l = { players: ["a"], captain: "", keeper: "" };
  assert.equal(setMark(l, "keeper", "z").keeper, "");
  assert.equal(setMark(setMark(l, "keeper", "a"), "keeper", "a").keeper, "");
});

test("startFromSquad takes the squad's captain and keeper", () => {
  const squad = [
    { member_id: "a", roles: ["captain"] },
    { member_id: "b", roles: [] },
    { member_id: "c", roles: ["keeper"] },
  ];
  assert.deepEqual(startFromSquad(squad, 2), { players: ["a", "b"], captain: "a", keeper: "" });
  assert.deepEqual(startFromSquad(squad, null).keeper, "c");
});

test("changedFields", () => {
  const a = { players: ["a", "b"], captain: "a", keeper: "" };
  assert.deepEqual(changedFields(a, { ...a, players: ["b", "a"] }), ["players"]);
  assert.deepEqual(changedFields(a, { ...a, keeper: "b" }), ["keeper"]);
});
