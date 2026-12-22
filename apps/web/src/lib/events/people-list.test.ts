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
  over_limit: false,
  balance_due: 0,
  ...extra,
});

const people = [
  person("Example One", { over_limit: true, name_hi: "उदाहरण" }),
  person("Example Two", { balance_due: 100, phone: "+919800000001" }),
];

test("the filters show only who they name", () => {
  assert.equal(peopleShown(people, "all", "").length, 2);
  assert.deepEqual(peopleShown(people, "over", "").map((p) => p.name), ["Example One"]);
  assert.deepEqual(peopleShown(people, "due", "").map((p) => p.name), ["Example Two"]);
});

test("search looks for every word, in either language, and in the phone", () => {
  assert.deepEqual(peopleShown(people, "all", "unit two").map((p) => p.name), ["Example Two"]);
  assert.deepEqual(peopleShown(people, "all", "उदाहरण").map((p) => p.name), ["Example One"]);
  assert.deepEqual(peopleShown(people, "all", "98000").map((p) => p.name), ["Example Two"]);
  assert.equal(peopleShown(people, "over", "two").length, 0);
});
