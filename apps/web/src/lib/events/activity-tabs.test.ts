import assert from "node:assert/strict";
import test from "node:test";

import { firstGroup, orderActivityTabs, resolveDefaultActivityTab } from "./activity-tabs.ts";

test("orderActivityTabs always places participants first", () => {
  assert.deepEqual(orderActivityTabs("KNOCKOUT"), ["participants", "bracket", "matches"]);
  assert.deepEqual(orderActivityTabs("GROUPS_KNOCKOUT"), [
    "participants",
    "bracket",
    "matches",
  ]);
  assert.deepEqual(orderActivityTabs("ROUND_ROBIN"), [
    "participants",
    "standings",
    "matches",
  ]);
  assert.deepEqual(orderActivityTabs("knockout"), ["participants", "bracket", "matches"]);
  assert.deepEqual(orderActivityTabs("round_robin"), [
    "participants",
    "standings",
    "matches",
  ]);
  assert.deepEqual(orderActivityTabs("PERFORMANCE"), ["participants", "matches"]);
  assert.deepEqual(orderActivityTabs(undefined), ["participants", "matches"]);
});

test("resolveDefaultActivityTab defaults to participants before draw lock or activity start", () => {
  assert.equal(
    resolveDefaultActivityTab({
      format: "KNOCKOUT",
      drawLocked: false,
      matchesCount: 0,
      performancesCount: 0,
    }),
    "participants",
  );
  assert.equal(
    resolveDefaultActivityTab({
      format: "ROUND_ROBIN",
      requestedTab: null,
      drawLocked: false,
      matchesCount: 0,
      performancesCount: 0,
    }),
    "participants",
  );
  assert.equal(
    resolveDefaultActivityTab({
      format: "PARTICIPATION",
      requestedTab: "",
      drawLocked: false,
      matchesCount: 0,
      performancesCount: 0,
    }),
    "participants",
  );
});

test("resolveDefaultActivityTab selects competition tab once draw is locked or started", () => {
  assert.equal(
    resolveDefaultActivityTab({
      format: "KNOCKOUT",
      drawLocked: true,
      matchesCount: 0,
      performancesCount: 0,
    }),
    "bracket",
  );
  assert.equal(
    resolveDefaultActivityTab({
      format: "GROUPS_KNOCKOUT",
      drawLocked: false,
      matchesCount: 4,
      performancesCount: 0,
    }),
    "bracket",
  );
  assert.equal(
    resolveDefaultActivityTab({
      format: "ROUND_ROBIN",
      drawLocked: true,
      matchesCount: 2,
      performancesCount: 0,
    }),
    "standings",
  );
  assert.equal(
    resolveDefaultActivityTab({
      format: "PARTICIPATION",
      drawLocked: false,
      matchesCount: 0,
      performancesCount: 3,
    }),
    "matches",
  );
});

test("resolveDefaultActivityTab honors valid requestedTab and ignores invalid ones", () => {
  assert.equal(
    resolveDefaultActivityTab({
      format: "KNOCKOUT",
      requestedTab: "matches",
      drawLocked: false,
      matchesCount: 0,
      performancesCount: 0,
    }),
    "matches",
  );
  assert.equal(
    resolveDefaultActivityTab({
      format: "ROUND_ROBIN",
      requestedTab: "PARTICIPANTS",
      drawLocked: true,
      matchesCount: 6,
      performancesCount: 0,
    }),
    "participants",
  );
  assert.equal(
    resolveDefaultActivityTab({
      format: "ROUND_ROBIN",
      requestedTab: "bracket",
      drawLocked: false,
      matchesCount: 0,
      performancesCount: 0,
    }),
    "participants",
  );
  assert.equal(
    resolveDefaultActivityTab({
      format: "KNOCKOUT",
      requestedTab: "unknown",
      drawLocked: true,
      matchesCount: 1,
      performancesCount: 0,
    }),
    "bracket",
  );
});

test("a game opens on the group that is on now, else on the first with entries", () => {
  const women = { id: "women", registrations_count: 4 };
  const men = { id: "men", registrations_count: 4, on_now: true };
  const empty = { id: "empty", registrations_count: 0 };
  assert.equal(firstGroup([empty, women, men])?.id, "men");
  assert.equal(firstGroup([empty, women, { ...men, on_now: false }])?.id, "women");
  assert.equal(firstGroup([empty])?.id, "empty");
  assert.equal(firstGroup([]), undefined);
});
