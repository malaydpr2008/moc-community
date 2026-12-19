import assert from "node:assert/strict";
import { test } from "node:test";

import { agoParts, dayOf, fromLocalInput, itemState, toLocalInput } from "./live.ts";

test("states people see", () => {
  assert.equal(itemState({ status: "IN_PROGRESS" }), "live");
  assert.equal(itemState({ status: "IN_PROGRESS", stale: true }), "waiting");
  assert.equal(itemState({ status: "PERFORMING" }), "live");
  assert.equal(itemState({ status: "SCHEDULED", delayed: true }), "delayed");
  assert.equal(itemState({ status: "SCHEDULED" }), "upcoming");
  assert.equal(itemState({ status: "WALKOVER" }), "finished");
  assert.equal(itemState({ status: "CANCELLED" }), "cancelled");
});

test("how long ago", () => {
  const now = Date.parse("2027-01-02T06:00:00Z");
  assert.deepEqual(agoParts("2027-01-02T05:59:50Z", now), { unit: "s", n: 10 });
  assert.deepEqual(agoParts("2027-01-02T05:57:00Z", now), { unit: "min", n: 3 });
  assert.deepEqual(agoParts("2027-01-02T03:30:00Z", now), { unit: "h", n: 2 });
});

test("days and form times are in India time", () => {
  // 20:00 UTC on 1 Jan is 01:30 on 2 Jan in India.
  assert.equal(dayOf("2027-01-01T20:00:00Z"), "2027-01-02");
  assert.equal(toLocalInput("2027-01-02T06:00:00Z"), "2027-01-02T11:30");
  assert.equal(fromLocalInput("2027-01-02T11:30"), "2027-01-02T06:00:00.000Z");
  assert.equal(fromLocalInput(""), null);
});
