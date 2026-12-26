import assert from "node:assert/strict";
import { test } from "node:test";

import type { MatchLive } from "@moc-community/api-client";

import { chaseFrom, isCounted, keepPolling, minutesSince, needsMatch } from "./live-score.ts";

test("minutes since the last answer", () => {
  assert.equal(minutesSince(0, 59_000), 0);
  assert.equal(minutesSince(0, 3 * 60_000 + 5), 3);
  assert.equal(minutesSince(10_000, 0), 0);
});

test("polling stops when the match is over", () => {
  assert.equal(keepPolling("IN_PROGRESS"), true);
  assert.equal(keepPolling("SCHEDULED"), true);
  assert.equal(keepPolling("COMPLETED"), false);
  assert.equal(keepPolling("WALKOVER"), false);
});

test("typed scores stand in the match itself, counted ones come with the live answer", () => {
  assert.equal(isCounted({ ball_setup: { overs: 8 } }), true);
  assert.equal(isCounted({ rally_setup: { best_of: 3 } }), true);
  assert.equal(isCounted({ sets: [{ a: 25, b: 19 }] }), false);
  assert.equal(isCounted(null), false);
});

test("the page asks for the whole match when it begins, ends or an innings is over", () => {
  const live = (more: Partial<MatchLive>): MatchLive => ({ version: "1", unchanged: false, status: "IN_PROGRESS", innings: 1, match_over: false, ...more });
  assert.equal(needsMatch("SCHEDULED", null, live({})), true);
  assert.equal(needsMatch("IN_PROGRESS", null, live({})), false);
  assert.equal(needsMatch("IN_PROGRESS", live({}), live({ runs: 40 })), false);
  assert.equal(needsMatch("IN_PROGRESS", live({}), live({ innings: 2 })), true);
  assert.equal(needsMatch("IN_PROGRESS", live({}), live({ match_over: true })), true);
  assert.equal(needsMatch("IN_PROGRESS", live({ match_over: true }), live({ match_over: true, status: "COMPLETED" })), true);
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
