import assert from "node:assert/strict";
import test from "node:test";

import { personChange, personProblem, typedFrom } from "./entry-form.ts";

const guest = {
  member_id: "m1", team_member_id: null, is_guest: true, has_birth_date: false, full_name: "Ravi", full_name_hi: "",
  village_unit: "", village_unit_hi: "", phone: "", approx_age: null, gender: "",
};

test("only what was changed is sent, with what stood there before", () => {
  const typed = typedFrom(guest);
  assert.equal(personChange(guest, typed), null);
  assert.equal(personChange(guest, { ...typed, full_name: " Ravi " }), null);
  assert.deepEqual(personChange(guest, { ...typed, village_unit: " Hill  Side ", approx_age: "42" }), {
    village_unit: "Hill Side", approx_age: 42, target_member_id: "m1", shown: { village_unit: "", approx_age: null },
  });
});

test("a partner known only by name is found by the place in the team", () => {
  const mina = { ...guest, member_id: null, team_member_id: "t1", full_name: "Mina", approx_age: 30 };
  assert.deepEqual(personChange(mina, { ...typedFrom(mina), approx_age: "" }), {
    approx_age: null, target_team_member_id: "t1", shown: { approx_age: 30 },
  });
});

test("a name is needed, and an age is a number of years", () => {
  const typed = typedFrom(guest);
  assert.equal(personProblem(typed), null);
  assert.equal(personProblem({ ...typed, full_name: " " }), "name");
  for (const age of ["0", "121", "4x"]) assert.equal(personProblem({ ...typed, approx_age: age }), "age");
});
