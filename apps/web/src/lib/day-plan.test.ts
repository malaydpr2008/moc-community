import assert from "node:assert/strict";
import { test } from "node:test";

import type { PlanGameSettings, PlanSettings } from "@moc-community/api-client";

import { changeDay, changeGame, hoursOk, inHours, lenders, stepMinutes, stepRest, toggleDay } from "./day-plan.ts";

const game = (id: string, same_as: string | null = null): PlanGameSettings => ({
  id,
  place: "COURT",
  count: 1,
  minutes: 20,
  rest: 10,
  days: [1, 2],
  start: null,
  same_as,
});
const settings: PlanSettings = {
  days: [
    { start: "09:00", end: "18:00" },
    { start: "09:00", end: "18:00" },
  ],
  lunch: { start: "13:00", end: "14:00" },
  games: [game("a"), game("b", "a"), game("c")],
};

test("minutes go by one up to ten, then by five, and stay in their limits", () => {
  assert.deepEqual([5, 9, 10, 12, 20, 360].map((n) => stepMinutes(n, true)), [6, 10, 15, 15, 25, 360]);
  assert.deepEqual([1, 5, 10, 12, 15, 20].map((n) => stepMinutes(n, false)), [1, 4, 9, 10, 10, 15]);
  assert.deepEqual([stepRest(0, false), stepRest(0, true), stepRest(12, false), stepRest(180, true)], [0, 5, 10, 180]);
});

test("a change touches only its own game or day", () => {
  const next = changeGame(settings, "c", { count: 3 });
  assert.deepEqual(next.games.map((g) => g.count), [1, 1, 3]);
  assert.equal(settings.games[2]?.count, 1);
  assert.deepEqual(changeDay(settings, 2, { end: "20:00" }).days.map((d) => d.end), ["18:00", "20:00"]);
});

test("a game always keeps one day", () => {
  assert.deepEqual(toggleDay([1, 2], 1), [2]);
  assert.deepEqual(toggleDay([2], 2), [2]);
  assert.deepEqual(toggleDay([2], 1), [1, 2]);
});

test("nobody borrows from a game that borrows itself", () => {
  assert.deepEqual(lenders(settings, "a"), []);
  assert.deepEqual(lenders(settings, "b"), ["a", "c"]);
  assert.deepEqual(lenders(settings, "c"), ["a"]);
});

test("hours must be filled and end after they begin", () => {
  assert.equal(hoursOk(settings), true);
  assert.equal(hoursOk({ ...settings, lunch: null }), true);
  assert.equal(hoursOk(changeDay(settings, 1, { end: "08:00" })), false);
  assert.equal(hoursOk(changeDay(settings, 1, { start: "" })), false);
  assert.deepEqual(inHours(135), { hours: 2, minutes: 15 });
});
