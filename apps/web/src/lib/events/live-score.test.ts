import assert from "node:assert/strict";
import { test } from "node:test";

import { chaseFrom, keepPolling, minutesSince } from "./live-score.ts";

test("minutes since the last answer", () => {
  assert.equal(minutesSince(0, 59_000), 0);
  assert.equal(minutesSince(0, 3 * 60_000 + 5), 3);
  assert.equal(minutesSince(10_000, 0), 0);
});

test("polling stops when the match is over", () => {
  assert.equal(keepPolling("IN_PROGRESS", false), true);
  assert.equal(keepPolling("IN_PROGRESS", true), false);
  assert.equal(keepPolling("COMPLETED", false), false);
  assert.equal(keepPolling("WALKOVER", false), false);
});

test("the chase line comes from the live block only while a chase is on", () => {
  assert.deepEqual(chaseFrom({ live: { need_runs: 4, balls_left: 2, match_over: false } }), {
    need: 4,
    balls: 2,
  });
  assert.equal(chaseFrom({ live: { need_runs: null, balls_left: null } }), null);
  assert.equal(chaseFrom({ live: { need_runs: 0, balls_left: 1, match_over: true } }), null);
  assert.equal(chaseFrom(null), null);
});
