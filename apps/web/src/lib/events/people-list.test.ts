import assert from "node:assert/strict";
import { test } from "node:test";

import { peopleShown } from "./people-list.ts";

const person = (name: string, extra: Partial<Parameters<typeof peopleShown>[0][number]> = {}) => ({
  name,
  name_hi: "",
  village_unit: "Example Unit",
  village_unit_hi: "",
  phone: "",
  invoice_number: "",
  person_number: "",
  has_birth_date: true,
  games: [] as { name: string }[],
  cultural: [] as { name: string }[],
  fun: [] as { name: string }[],
  over_limit: false,
  total: 0,
  waivers: [],
  ...extra,
});

const people = [
  person("Example One", { over_limit: true, name_hi: "उदाहरण" }),
  person("Example Two", { total: 100, phone: "+919800000001" }),
  // Only a fun game that costs nothing is not the same as being freed.
  person("Example Three", { waivers: [{ reason: "STUDIES", note: "" }] }),
];

test("the filters show only who they name", () => {
  assert.equal(peopleShown(people, "all", "").length, 3);
  assert.deepEqual(peopleShown(people, "over", "").map((p) => p.name), ["Example One"]);
  assert.deepEqual(peopleShown(people, "fee", "").map((p) => p.name), ["Example Two"]);
  assert.deepEqual(peopleShown(people, "nofee", "").map((p) => p.name), ["Example Three"]);
});

test("search looks for every word, in either language, and in the phone", () => {
  assert.deepEqual(peopleShown(people, "all", "unit two").map((p) => p.name), ["Example Two"]);
  assert.deepEqual(peopleShown(people, "all", "उदाहरण").map((p) => p.name), ["Example One"]);
  assert.deepEqual(peopleShown(people, "all", "98000").map((p) => p.name), ["Example Two"]);
  assert.equal(peopleShown(people, "over", "two").length, 0);
});

test("the lists for planning: several games, no birth date, no mobile, and the person number", () => {
  const some = [
    person("One", { games: [{ name: "a" }], fun: [{ name: "b" }], phone: "1", person_number: "P-0007" }),
    person("Two", { games: [{ name: "a" }, { name: "a" }], has_birth_date: false, phone: "2" }),
    person("Three"),
  ];
  assert.deepEqual(peopleShown(some, "several", "").map((p) => p.name), ["One"]);
  assert.deepEqual(peopleShown(some, "nodob", "").map((p) => p.name), ["Two"]);
  assert.deepEqual(peopleShown(some, "nophone", "").map((p) => p.name), ["Three"]);
  const villages = [person("B", { village_unit: "Y" }), person("C", { village_unit: "X" }), person("A", { village_unit: "Y" })];
  assert.deepEqual(peopleShown(villages, "nophone", "").map((p) => p.name), ["C", "A", "B"]);
  assert.deepEqual(peopleShown(some, "all", "p-0007").map((p) => p.name), ["One"]);
});
