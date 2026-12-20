import assert from "node:assert/strict";
import { test } from "node:test";

import { entryPick, initials, roleLabel, squadOrder, toggleRole } from "./teams.ts";

const ROLES = [
  { code: "captain", en: "Captain", hi: "कप्तान", one: true },
  { code: "vice_captain", en: "Vice-captain", hi: "", one: true },
  { code: "keeper", en: "Wicket-keeper", hi: "विकेटकीपर" },
];

test("roleLabel uses the reader's language, else the other one", () => {
  assert.equal(roleLabel(ROLES, "captain", "hi"), "कप्तान");
  assert.equal(roleLabel(ROLES, "vice_captain", "hi"), "Vice-captain");
  assert.equal(roleLabel(ROLES, "gone", "en"), "gone");
});

test("toggleRole adds and removes", () => {
  assert.deepEqual(toggleRole(["keeper"], "captain"), ["keeper", "captain"]);
  assert.deepEqual(toggleRole(["keeper", "captain"], "keeper"), ["captain"]);
});

test("squadOrder puts the captain and vice-captain first", () => {
  const players = [
    { full_name: "Zed", roles: [] },
    { full_name: "Vice", roles: ["vice_captain"] },
    { full_name: "Amit", roles: ["keeper"] },
    { full_name: "Cap", roles: ["captain"] },
  ];
  assert.deepEqual(
    squadOrder(players, ROLES).map((p) => p.full_name),
    ["Cap", "Vice", "Amit", "Zed"],
  );
});

test("initials", () => {
  assert.equal(initials("Ravi Kumar Bhatt"), "RB");
  assert.equal(initials("Sita"), "S");
});

test("entryPick ticks the free squad up to the limit, or the entry once entered", () => {
  const players = [
    { member_id: "a", in_entry: false, in_squad: true },
    { member_id: "b", in_entry: true, in_squad: true, other_team: "Joshi XI" },
    { member_id: "c", in_entry: true, in_squad: false },
    { member_id: "d", in_entry: false, in_squad: true },
    { member_id: "e", in_entry: false, in_squad: true },
  ];
  assert.deepEqual([...entryPick(players, 2, false)], ["a", "d"]);
  assert.deepEqual([...entryPick(players, null, false)], ["a", "d", "e"]);
  assert.deepEqual([...entryPick(players, 2, true)], ["b", "c"]);
});
