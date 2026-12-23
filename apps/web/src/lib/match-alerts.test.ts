import assert from "node:assert/strict";
import { test } from "node:test";

import { matchAlertNote } from "./match-alerts.ts";

test("a phone that rings keeps the wish, and off is always possible", () => {
  assert.deepEqual(matchAlertNote(true, "on", false), { keeps: true, note: "on" });
  assert.deepEqual(matchAlertNote(false, "denied", false), { keeps: true, note: "off" });
});

test("a visitor is not left waiting for an alert that cannot come", () => {
  for (const phone of ["denied", "install", "unsupported", "failed"] as const) {
    assert.deepEqual(matchAlertNote(true, phone, false), { keeps: false, note: phone });
  }
  assert.equal(matchAlertNote(true, "unavailable", false).note, "failed");
});

test("a member sees it on the website all the same", () => {
  assert.deepEqual(matchAlertNote(true, "denied", true), { keeps: true, note: "onlyHere" });
  assert.deepEqual(matchAlertNote(true, "install", true), { keeps: true, note: "install" });
});
