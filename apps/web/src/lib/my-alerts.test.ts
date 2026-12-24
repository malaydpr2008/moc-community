import assert from "node:assert/strict";
import { test } from "node:test";

import { liveJob, minutesUntil, readSeen, unseen, withSeen } from "./my-alerts.ts";

const next = { id: "SCORE_NEXT:e:1", kind: "SCORE_NEXT" };
const now = { id: "SCORE_NOW:e:1", kind: "SCORE_NOW" };

test("the bell counts again when the match goes live", () => {
  const seen = withSeen([], [next]);
  assert.equal(unseen([next], seen), 0);
  assert.equal(unseen([now], seen), 1);
});

test("what was seen is kept once, and not for ever", () => {
  assert.deepEqual(withSeen(["a", next.id], [next]), ["a", next.id]);
  const many = Array.from({ length: 100 }, (_, i) => String(i));
  assert.equal(withSeen(many, [now]).length, 60);
  assert.equal(withSeen(many, [now]).at(-1), now.id);
});

test("broken storage counts as nothing seen", () => {
  assert.deepEqual(readSeen(null), []);
  assert.deepEqual(readSeen("{oops"), []);
  assert.deepEqual(readSeen('{"a":1}'), []);
  assert.deepEqual(readSeen('["a",2]'), ["a"]);
});

test("the strip stays away from the pages where scoring is done", () => {
  assert.equal(liveJob([next, now], "/"), now);
  assert.equal(liveJob([next], "/"), null);
  for (const path of ["/work/score/1", "/work/score/1/points", "/work/scorecard/1", "/work/events/fair/control", "/work/events/fair/stage/1"]) {
    assert.equal(liveJob([now], path), null);
  }
});

test("an announced match counts down and never below zero", () => {
  const now = Date.parse("2027-01-02T05:00:00Z");
  assert.equal(minutesUntil("2027-01-02T05:14:20Z", now), 15);
  assert.equal(minutesUntil("2027-01-02T04:50:00Z", now), 0);
});
