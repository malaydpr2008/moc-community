import assert from "node:assert/strict";
import { test } from "node:test";

import { EMPTY_MEMBER, changedFields, normalizePhone } from "./members.ts";

test("phones written many ways", () => {
  for (const raw of ["98765 43210", "09876543210", "919876543210", "+91 98765-43210", "9876543210.0"]) {
    assert.equal(normalizePhone(raw), "+919876543210", raw);
  }
  assert.equal(normalizePhone(""), "");
  assert.equal(normalizePhone("12345"), null);
  assert.equal(normalizePhone("+44 20 7946 0958"), "+442079460958");
});

test("only changed fields are sent", () => {
  const before = { full_name: "Ram", phone: "+919876543210", date_of_birth: "1990-01-01" };
  const after = { ...EMPTY_MEMBER, full_name: "Ram ", phone: "+919876543210", address: "Main road" };
  assert.deepEqual(changedFields(before, after), { date_of_birth: null, address: "Main road" });
});
