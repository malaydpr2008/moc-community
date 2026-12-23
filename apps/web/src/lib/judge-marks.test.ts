import assert from "node:assert/strict";
import { test } from "node:test";

import { marksState, type MarkedEntry } from "./judge-marks.ts";

const entry = (id: string, rank: number | null, judges = 2, more: Partial<MarkedEntry> = {}, status = "COMPLETED"): MarkedEntry => ({
  performance: { status, registration_id: id },
  submitted_judges_count: judges,
  suggested_rank: rank,
  is_tied: false,
  ...more,
});

test("the three best are filled in when all marks are there", () => {
  const s = marksState({ assigned_judges_count: 2, entries: [entry("a", 1), entry("b", 2), entry("c", 3), entry("d", 4), entry("e", null, 0, {}, "ABSENT")] });
  assert.deepEqual(s, { missing: 0, tied: false, places: [{ rank: 1, registration_id: "a" }, { rank: 2, registration_id: "b" }, { rank: 3, registration_id: "c" }] });
});

test("nothing is filled in while a judge still has to mark somebody", () => {
  const s = marksState({ assigned_judges_count: 2, entries: [entry("a", 1), entry("b", 2, 1), entry("c", null, 0)] });
  assert.equal(s.missing, 2);
  assert.deepEqual(s.places, []);
});

test("equal marks share a place and are pointed out", () => {
  const s = marksState({ assigned_judges_count: 1, entries: [entry("a", 1, 1), entry("b", 2, 1, { is_tied: true }), entry("c", 2, 1, { is_tied: true })] });
  assert.equal(s.tied, true);
  assert.deepEqual(s.places.map((p) => p.rank), [1, 2, 2]);
});
