import assert from "node:assert/strict";
import { test } from "node:test";

import { findEntries } from "./entry-find.ts";

const LIST = [
  { id: "a", display_name: "Red Team", team_members: [{ member_id: "1", display_name: "Asha Testwala", village_unit: "Hilltown" }, { display_name: "Meera Sampleji" }] },
  { id: "b", display_name: "Blue Team", team_members: [{ member_id: "2", display_name: "अनिल डेमोकर" }] },
  { id: "c", member_id: "3", display_name: "Rohan Testwala", village_unit: "Riverside" },
];
const ids = (typed: string, known?: (id: string) => string | undefined) => findEntries(LIST, typed, known).map((f) => f.entry.id);

test("without words the whole list stays in its order", () => {
  assert.deepEqual(findEntries(LIST, "  ").map((f) => [f.entry.id, f.number, f.players.size]), [["a", 1, 0], ["b", 2, 0], ["c", 3, 0]]);
});

test("a player leads to the team, which keeps its number in the list", () => {
  const [found, ...others] = findEntries(LIST, "डेमोकर");
  assert.equal(others.length, 0);
  assert.deepEqual([found.entry.id, found.number, [...found.players]], ["b", 2, [0]]);
});

test("team names, single players, villages and parts of a word are found", () => {
  assert.deepEqual(ids("blue"), ["b"]);
  assert.deepEqual(ids("testw"), ["a", "c"]);
  assert.deepEqual(ids("river ROHAN"), ["c"]);
  assert.deepEqual(ids("hilltown"), ["a"]);
  assert.deepEqual(ids("nobody"), []);
});

test("the words belong to one person, not to two of the same team", () => {
  assert.deepEqual(ids("asha testwala"), ["a"]);
  assert.deepEqual(ids("asha sampleji"), []);
});

test("staff also find the other script and the phone number", () => {
  const known = (id: string) => (id === "2" ? "anil demokar +910000000001" : undefined);
  assert.deepEqual(ids("anil", known), ["b"]);
  assert.deepEqual(ids("0000000001", known), ["b"]);
  assert.deepEqual(ids("anil"), []);
});
