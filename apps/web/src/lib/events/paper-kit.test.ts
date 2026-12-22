import assert from "node:assert/strict";
import test from "node:test";

import { formGames, pages, pointBoxes, scheduleDays, setSheet, teamLines } from "./paper-kit.ts";

test("the set sheet follows the game's settings, with a shorter deciding set", () => {
  assert.deepEqual(setSheet({ best_of: 3, points_to_win: 25 }), { sets: [25, 25, 15], players: 6, unit: "Set" });
  assert.deepEqual(setSheet({ best_of: 5, points_to_win: 21, last_set_points: 21 }, 4).sets, [21, 21, 21, 21, 21]);
  assert.deepEqual(setSheet({ best_of: 1, points_to_win: 25 }).sets, [25]);
  assert.deepEqual(setSheet({ points_to_win: 11 }).sets, [11, 11, 11]);
  assert.deepEqual(setSheet({ points_to_win: 21 }).sets, [21, 21, 21]);
  assert.deepEqual(setSheet(null), setSheet({ best_of: "x", points_to_win: 0 }));
});

test("there are more boxes than the target, for a set that needs a two-point lead", () => {
  assert.deepEqual(pointBoxes(25), { boxes: 30, columns: 15 });
  assert.deepEqual(pointBoxes(15), { boxes: 20, columns: 20 });
  for (const n of [1, 5, 6, 11, 21, 30, 200]) assert.ok(pointBoxes(n).boxes >= n + 5);
});

test("a team sheet never leaves a player out", () => {
  assert.equal(teamLines(3, 10, 6), 10);
  assert.equal(teamLines(14, 10, 6), 14);
  assert.equal(teamLines(0, null, 6), 10);
  assert.equal(teamLines(0), 12);
});

test("the schedule is by day, ground and time, with open lines last and none lost", () => {
  const row = (id: string, starts_at: string | null, place: string) => ({ id, starts_at, place });
  const days = scheduleDays([
    row("none", null, "Ground 1"),
    row("late", "2027-01-02T09:00:00Z", "Ground 1"),
    row("early", "2027-01-02T04:00:00Z", "Ground 1"),
    row("ten", "2027-01-02T04:00:00Z", "Ground 10"),
    row("two", "2027-01-02T04:00:00Z", "Ground 2"),
    row("noplace", "2027-01-02T04:00:00Z", " "),
    // 20:00 UTC is already the next day in India.
    row("next", "2027-01-02T20:00:00Z", "Ground 1"),
  ]);
  assert.deepEqual(
    days.map((d) => [d.day, d.places.map((p) => [p.place, p.rows.map((r) => r.id)])]),
    [
      ["2027-01-02", [["Ground 1", ["early", "late"]], ["Ground 2", ["two"]], ["Ground 10", ["ten"]], ["", ["noplace"]]]],
      ["2027-01-03", [["Ground 1", ["next"]]]],
      ["", [["Ground 1", ["none"]]]],
    ],
  );
});

test("the paper form leaves out closed groups and games without a group", () => {
  const games = formGames([
    { name: "a", categories: [{ id: 1, registration_open: true }, { id: 2, registration_open: false }] },
    { name: "b", categories: [{ id: 3, registration_open: false }] },
  ]);
  assert.deepEqual(games.map((g) => [g.game.name, g.groups.map((c) => c.id)]), [["a", [1]]]);
});

test("pages keep every row", () => {
  assert.deepEqual(pages([1, 2, 3, 4, 5], 2), [[1, 2], [3, 4], [5]]);
  assert.deepEqual(pages([], 2), []);
});
