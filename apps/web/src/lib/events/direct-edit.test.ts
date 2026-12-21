import assert from "node:assert/strict";
import test from "node:test";

import {
  changedValues,
  editTarget,
  initialApproxAge,
  type DirectEditValues,
} from "./direct-edit.ts";
import type { ParticipantSheetRow } from "./sheet-api";

const opened: DirectEditValues = {
  full_name: "Asha",
  full_name_hi: "",
  approx_age: 26,
  payment_status: "PENDING",
  payment_note: "",
  status: "REGISTERED",
};

test("a name fix sends no payment, age or status", () => {
  assert.deepEqual(changedValues(opened, { ...opened, full_name: "Asha D" }), {
    full_name: "Asha D",
    full_name_hi: "",
  });
  assert.deepEqual(changedValues(opened, { ...opened }), {});
});

test("a payment change says which status staff were looking at", () => {
  assert.deepEqual(changedValues(opened, { ...opened, payment_status: "VERIFIED" }), {
    payment_status: "VERIFIED",
    payment_status_seen: "PENDING",
  });
  assert.deepEqual(changedValues(opened, { ...opened, payment_note: "Cash" }), {
    payment_note: "Cash",
    payment_status_seen: "PENDING",
  });
});

test("clearing a value is a change", () => {
  assert.deepEqual(changedValues(opened, { ...opened, approx_age: null }), { approx_age: null });
});

test("a partner known only by name is found by their place in the team", () => {
  const person = (member_id: string | null, team_member_id: string | null) =>
    ({ member_id, team_member_id }) as ParticipantSheetRow["members"][number];
  assert.deepEqual(editTarget(person("m1", "p1")), { target_member_id: "m1" });
  assert.deepEqual(editTarget(person(null, "p2")), { target_team_member_id: "p2" });
  assert.deepEqual(editTarget(undefined), {});
});

test("initialApproxAge leaves approx age blank when date_of_birth is present", () => {
  assert.equal(initialApproxAge({ date_of_birth: "2000-05-10", age: 26 }), "");
  assert.equal(initialApproxAge({ date_of_birth: " 2000-05-10 ", age: 26 }), "");
  assert.equal(initialApproxAge({ date_of_birth: "", age: 26 }), "26");
  assert.equal(initialApproxAge({ date_of_birth: "   ", age: 26 }), "26");
  assert.equal(initialApproxAge({ date_of_birth: "", age: null }), "");
  assert.equal(initialApproxAge(null), "");
  assert.equal(initialApproxAge(undefined), "");
});

test("editing date_of_birth when opened with a calculated age does not send approx_age", () => {
  const rowWithDob: DirectEditValues = {
    full_name: "Asha",
    full_name_hi: "",
    date_of_birth: "2000-05-10",
    approx_age: initialApproxAge({ date_of_birth: "2000-05-10", age: 26 })
      ? Number(initialApproxAge({ date_of_birth: "2000-05-10", age: 26 }))
      : null,
    notes: "",
  };
  assert.deepEqual(
    changedValues(rowWithDob, { ...rowWithDob, date_of_birth: "1998-05-10" }),
    { date_of_birth: "1998-05-10" },
  );
  // Even if a stale approx_age value is set while a date_of_birth is present, DOB wins.
  assert.deepEqual(
    changedValues(rowWithDob, {
      ...rowWithDob,
      date_of_birth: "1998-05-10",
      approx_age: 26,
    }),
    { date_of_birth: "1998-05-10" },
  );
});

test("adding a date_of_birth over an approx_age does not save approx_age", () => {
  const noDobOpened: DirectEditValues = {
    full_name: "Asha",
    full_name_hi: "",
    date_of_birth: null,
    approx_age: 26,
    notes: "",
  };
  assert.deepEqual(
    changedValues(noDobOpened, { ...noDobOpened, date_of_birth: "1999-01-15" }),
    { date_of_birth: "1999-01-15" },
  );
  assert.deepEqual(
    changedValues(noDobOpened, {
      ...noDobOpened,
      date_of_birth: "1999-01-15",
      approx_age: 27,
    }),
    { date_of_birth: "1999-01-15" },
  );
});

test("editing only another field does not send approx_age", () => {
  const noDobOpened: DirectEditValues = {
    full_name: "Asha",
    full_name_hi: "",
    date_of_birth: null,
    approx_age: 26,
    notes: "",
  };
  assert.deepEqual(changedValues(noDobOpened, { ...noDobOpened, notes: "Verified" }), {
    notes: "Verified",
  });
  assert.deepEqual(
    changedValues(noDobOpened, { ...noDobOpened, full_name: "Asha Devi" }),
    { full_name: "Asha Devi", full_name_hi: "" },
  );
});

test("explicitly entering or clearing approx_age when DOB is absent sends approx_age", () => {
  const blankOpened: DirectEditValues = {
    full_name: "Asha",
    full_name_hi: "",
    date_of_birth: null,
    approx_age: null,
    notes: "",
  };
  assert.deepEqual(changedValues(blankOpened, { ...blankOpened, approx_age: 30 }), {
    approx_age: 30,
  });
  const hadDobOpened: DirectEditValues = {
    full_name: "Asha",
    full_name_hi: "",
    date_of_birth: "2000-05-10",
    approx_age: null,
    notes: "",
  };
  assert.deepEqual(
    changedValues(hadDobOpened, { ...hadDobOpened, date_of_birth: null, approx_age: 25 }),
    { date_of_birth: null, approx_age: 25 },
  );
});

test("clearing a stale approx_age while keeping DOB is still allowed", () => {
  const staleOpened: DirectEditValues = {
    full_name: "Asha",
    full_name_hi: "",
    date_of_birth: "2000-05-10",
    approx_age: 26,
    notes: "",
  };
  assert.deepEqual(changedValues(staleOpened, { ...staleOpened, approx_age: null }), {
    approx_age: null,
  });
});
