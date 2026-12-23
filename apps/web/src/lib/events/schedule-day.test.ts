import assert from "node:assert/strict";
import { test } from "node:test";

import { canWaitFor, dateOfDay, dayItems, firstDay, groupByTime, itemsOfEntries } from "./schedule-day.ts";
import type { ProjectedScheduleTrack } from "./schedule";

const block = (id: string, extra: object) => ({
  id,
  title: "",
  title_hi: "",
  order_index: 0,
  duration_minutes: 30,
  state: "QUEUED",
  projected_start_at: null,
  projected_end_at: null,
  ...extra,
});
const tracks = [
  {
    id: "t1",
    title: "Court 1",
    title_hi: "कोर्ट 1",
    day_number: 1,
    blocks: [
      block("b1", { category_id: "c1", match_id: "m1", projected_start_at: "2027-01-02T03:30:00.000Z", title: "Alpha · Singles" }),
      block("b2", { category_id: "c1", projected_start_at: "2027-01-02T04:00:00.000Z", title: "Second round" }),
    ],
  },
  {
    id: "t2",
    title: "Beta",
    title_hi: "बीटा",
    day_number: 1,
    activity_module_id: "g2",
    blocks: [
      block("b3", { category_id: "c2", projected_start_at: "2027-01-02T03:30:20.000Z" }),
      block("b4", { title: "Prizes", title_hi: "पुरस्कार" }),
    ],
  },
] as unknown as ProjectedScheduleTrack[];
const lookup = {
  modules: [
    { id: "g1", name: "Alpha", name_hi: "अल्फ़ा", slug: "alpha" },
    { id: "g2", name: "Beta", name_hi: "बीटा", slug: "beta" },
  ],
  categories: [
    { id: "c1", module_id: "g1", name: "Singles", name_hi: "एकल" },
    { id: "c2", module_id: "g2", name: "Open", name_hi: "" },
  ],
  matches: [
    { id: "m1", side_a_name: "Asha", side_b_name: "Meera", side_a_registration_id: "r1", side_b_registration_id: "r2" },
  ],
};
const items = dayItems("en", tracks, lookup);

test("an item says the game, who plays and where, and repeats nothing", () => {
  assert.deepEqual(
    items.map((i) => [i.title, i.detail, i.place]),
    [
      ["Alpha", "Singles, Asha – Meera", "Court 1"],
      ["Alpha", "Singles, Second round", "Court 1"],
      ["Beta", "Open", ""],
      ["Beta", "Prizes", ""],
    ],
  );
  assert.equal(dayItems("hi", tracks, lookup)[1]?.title, "अल्फ़ा");
});

test("only a match that did not begin yet has a bell", () => {
  assert.deepEqual(items.filter(canWaitFor).map((i) => i.matchId), ["m1"]);
  assert.equal(canWaitFor({ ...items[0]!, state: "IN_PROGRESS" }), false);
  // Started on the page of the scorer: the match knows it before the schedule does.
  const running = { ...lookup, matches: [{ ...lookup.matches[0]!, status: "IN_PROGRESS" }] };
  assert.equal(dayItems("en", tracks, running).some(canWaitFor), false);
});

test("items of the same minute share one row, and no time comes last", () => {
  assert.deepEqual(groupByTime(items).map((g) => g.items.map((i) => i.id)), [["b1", "b3"], ["b2"], ["b4"]]);
});

test("a person sees their own matches and the items of their whole group", () => {
  const ids = (reg: string, cat: string) =>
    itemsOfEntries(items, [{ registrationId: reg, categoryId: cat }]).map((i) => i.id);
  assert.deepEqual(ids("r1", "c1"), ["b1", "b2"]);
  assert.deepEqual(ids("r9", "c1"), ["b2"]);
  assert.deepEqual(ids("r9", "c9"), []);
});

test("days are dates, and today opens first", () => {
  assert.equal(dateOfDay("2026-12-31", 2), "2027-01-01");
  assert.equal(firstDay([1, 2], "2027-01-02", "2027-01-03"), 2);
  assert.equal(firstDay([1, 2], "2027-01-02", "2026-12-22"), 1);
});
