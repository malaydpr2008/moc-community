import assert from "node:assert/strict";
import { test } from "node:test";

import { groupFromPeople, newPartnerName, partnerFound } from "./partner.ts";

const people = [
  { id: "1", full_name: "Asha Example", full_name_hi: "आशा", village_unit: "North" },
  { id: "2", full_name: "Example Asha", village_unit: "South" },
  { id: "3", full_name: "Bela Example", village_unit: null },
];

test("people are found by name in both languages and by village, and not when they are in the group", () => {
  assert.deepEqual(partnerFound(people, "asha", new Set()).free.map((p) => p.id), ["1", "2"]);
  assert.deepEqual(partnerFound(people, "  asha  south", new Set()).free.map((p) => p.id), ["2"]);
  assert.deepEqual(partnerFound(people, "आशा", new Set()).free.map((p) => p.id), ["1"]);
  const example = partnerFound(people, "example", new Set(["1", "2"]));
  assert.deepEqual([example.free.map((p) => p.id), example.here.map((p) => p.id)], [["3"], ["2", "1"]]);
  assert.deepEqual(partnerFound(people, " ", new Set()), { free: [], here: [] });
});

test("a new name is tidied, and one letter is no name", () => {
  assert.equal(newPartnerName("  Chetan   Trial "), "Chetan Trial");
  assert.equal(newPartnerName("C"), "");
});

test("the others who look in the same group, without the person", () => {
  const game = (group_id: string, looking_entry: string | null = null) => ({ group_id, looking_entry });
  const person = (member_id: string, ...games: ReturnType<typeof game>[]) => ({ member_id, name: member_id, name_hi: "", village_unit: "", games, cultural: [], fun: [] });
  const found = groupFromPeople(
    [person("a", game("g", "e1")), person("b", game("g", "e2"), game("h")), person("c", game("g")), person("d", game("h", "e3"))],
    "g",
    "a",
  );
  assert.deepEqual(found.looking.map((l) => l.entry), ["e2"]);
  assert.deepEqual([...found.inGroup], ["a", "b", "c"]);
});
