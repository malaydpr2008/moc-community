import assert from "node:assert/strict";
import { test } from "node:test";

import { ageOn, entryChoices, fitsGroup, groupFit, hasRule } from "./entries.ts";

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

test("filters by age group and gender; details not known still fit", () => {
  const women = { gender_filter: "FEMALE" };
  assert.deepEqual(
    people.filter((p) => fitsGroup(p, women)).map((p) => p.id),
    ["1", "3", "4"],
  );
  const openWomen = { age_group_filter: "OPEN", gender_filter: "FEMALE" };
  assert.deepEqual(
    people.filter((p) => fitsGroup(p, openWomen)).map((p) => p.id),
    ["1", "4"],
  );
  assert.deepEqual(groupFit(people[3], openWomen), { problems: [], unknown: ["age", "gender"] });
});

test("a library group counts age on the event's first day", () => {
  const ladies = { division: { age_min: 35, age_max: null, gender: "FEMALE" }, age_on: "2027-01-02" };
  const woman = (dob: string) => ({ id: dob, full_name: "W", gender: "FEMALE", date_of_birth: dob });
  assert.ok(fitsGroup(woman("1992-01-02"), ladies));
  assert.ok(!fitsGroup(woman("1992-01-03"), ladies));
  assert.deepEqual(groupFit({ id: "m", full_name: "M", gender: "MALE", date_of_birth: "1980-01-01" }, ladies).problems, ["gender"]);
  // The library group wins over the old filters.
  assert.ok(fitsGroup(woman("1980-01-01"), { ...ladies, age_group_filter: "UNDER_12" }));
  assert.equal(ageOn("2015-06-30", "2027-01-02"), 11);
  assert.ok(hasRule(ladies) && !hasRule({ division: { age_min: null, age_max: null, gender: "" } }));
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
    ["3", "4", "1"],
  );
});
