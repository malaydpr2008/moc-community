import assert from "node:assert/strict";
import { test } from "node:test";

import { entryChoices, fitsGroup } from "./entries.ts";

const people = [
  {
    id: "1",
    full_name: "Sita Devi",
    phone: "+919876500001",
    age_group: "OPEN",
    gender: "FEMALE",
  },
  {
    id: "2",
    full_name: "Ram Lal",
    phone: "+919876500002",
    age_group: "OPEN",
    gender: "MALE",
  },
  {
    id: "3",
    full_name: "Asha",
    phone: "",
    age_group: "UNDER_16",
    gender: "FEMALE",
  },
  { id: "4", full_name: "Bina", phone: "", age_group: "", gender: "" },
];

test("an empty filter fits everyone", () => {
  assert.ok(people.every((p) => fitsGroup(p, {})));
  assert.ok(fitsGroup(people[0], { age_group_filter: "", gender_filter: "" }));
});

test("filters by age group and gender; missing details do not fit", () => {
  const women = { gender_filter: "FEMALE" };
  assert.deepEqual(
    people.filter((p) => fitsGroup(p, women)).map((p) => p.id),
    ["1", "3"],
  );
  const openWomen = { age_group_filter: "OPEN", gender_filter: "FEMALE" };
  assert.deepEqual(
    people.filter((p) => fitsGroup(p, openWomen)).map((p) => p.id),
    ["1"],
  );
});

test("choices leave out entered people, search names and phones, sort by name", () => {
  const all = entryChoices(people, {}, new Set(["2"]), "", false);
  assert.deepEqual(
    all.map((p) => p.id),
    ["3", "4", "1"],
  );
  assert.deepEqual(
    entryChoices(people, {}, new Set(), "devi si", false).map((p) => p.id),
    ["1"],
  );
  assert.deepEqual(
    entryChoices(people, {}, new Set(), "500002", false).map((p) => p.id),
    ["2"],
  );
  assert.deepEqual(
    entryChoices(people, { gender_filter: "FEMALE" }, new Set(), "", true).map(
      (p) => p.id,
    ),
    ["3", "1"],
  );
});
