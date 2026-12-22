import assert from "node:assert/strict";
import { test } from "node:test";

import {
  dateInWords,
  daysOf,
  decades,
  gridStep,
  monthsOf,
  readIso,
  toIso,
  yearsOf,
} from "./birth-date.ts";

const TODAY = "2026-12-22";

test("the decades go from today back to the oldest members", () => {
  const all = decades(TODAY);
  assert.equal(all[0], 2020);
  assert.equal(all.at(-1), 1910);
  assert.equal(all.length, 12);
});

test("a date that has not come yet cannot be chosen", () => {
  assert.deepEqual(yearsOf(2020, TODAY), [2020, 2021, 2022, 2023, 2024, 2025, 2026]);
  assert.equal(yearsOf(1990, TODAY).length, 10);
  assert.equal(monthsOf(2026, "2026-03-05").length, 3);
  assert.equal(monthsOf(1998, TODAY).length, 12);
  assert.equal(daysOf(2026, 12, TODAY).at(-1), 22);
});

test("each month has its own days, also in a leap year", () => {
  assert.equal(daysOf(2000, 2, TODAY).length, 29);
  assert.equal(daysOf(1900, 2, TODAY).length, 28);
  assert.equal(daysOf(1998, 4, TODAY).length, 30);
});

test("the date is shown with the month as a word, in both languages", () => {
  assert.equal(dateInWords("1998-03-05", "en"), "5 March 1998");
  assert.equal(dateInWords("1998-03-05", "hi"), "5 मार्च 1998");
  assert.equal(dateInWords("", "en"), "");
  assert.equal(dateInWords("05-03-1998", "en"), "");
});

test("a date is read and written without moving to another day", () => {
  assert.deepEqual(readIso("1998-03-05"), { year: 1998, month: 3, day: 5 });
  assert.equal(readIso("1998-02-30"), null);
  assert.equal(toIso({ year: 1998, month: 3, day: 5 }), "1998-03-05");
});

test("arrow keys move in the grid and stop at its edges", () => {
  assert.equal(gridStep("ArrowRight", 0, 12, 3), 1);
  assert.equal(gridStep("ArrowDown", 1, 12, 3), 4);
  assert.equal(gridStep("ArrowUp", 1, 12, 3), 1);
  assert.equal(gridStep("End", 1, 12, 3), 11);
  assert.equal(gridStep("a", 1, 12, 3), null);
});
