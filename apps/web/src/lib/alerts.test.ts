import assert from "node:assert/strict";
import { test } from "node:test";

import { ALERTS_KEY, FOLLOWS_KEY, alertSupport, eventsWithAlerts, keyBytes, parseIds, toggleId } from "./alerts.ts";

const A = "11111111-2222-3333-4444-555555555555";
const B = "aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee";

test("stored follows are cleaned", () => {
  assert.deepEqual(parseIds(null), []);
  assert.deepEqual(parseIds("not json"), []);
  assert.deepEqual(parseIds('{"a":1}'), []);
  assert.deepEqual(parseIds(JSON.stringify([A, A, "x", 3, B])), [A, B]);
});

test("the events with alerts are read from what the phone keeps", () => {
  const keys = [FOLLOWS_KEY("cup"), ALERTS_KEY("cup"), "theme", ALERTS_KEY("fair")];
  assert.deepEqual(eventsWithAlerts({ length: keys.length, key: (i) => keys[i] ?? null }), ["cup", "fair"]);
});

test("toggle adds and removes", () => {
  assert.deepEqual(toggleId([A], B), [A, B]);
  assert.deepEqual(toggleId([A, B], A), [B]);
});

test("public key decodes from base64url", () => {
  assert.deepEqual(Array.from(keyBytes("AQID_w")), [1, 2, 3, 255]);
  assert.equal(keyBytes("B".repeat(87)).length, 65);
});

test("iPhones need the installed app", () => {
  const base = { maxTouchPoints: 5, hasPush: true };
  assert.equal(alertSupport({ ...base, userAgent: "iPhone OS 17", standalone: false }), "install");
  assert.equal(alertSupport({ ...base, userAgent: "iPhone OS 17", standalone: true }), "ok");
  assert.equal(alertSupport({ ...base, userAgent: "Macintosh", standalone: false }), "install"); // iPad
  assert.equal(alertSupport({ ...base, maxTouchPoints: 0, userAgent: "Android Chrome", standalone: false }), "ok");
  assert.equal(
    alertSupport({ maxTouchPoints: 0, hasPush: false, userAgent: "Old browser", standalone: false }),
    "unsupported",
  );
});
