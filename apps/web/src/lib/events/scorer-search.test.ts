import assert from "node:assert/strict";
import { test } from "node:test";

import { choicesFrom } from "./scorer-search.ts";

type Found = Parameters<typeof choicesFrom>[0][number];
type Offered = Parameters<typeof choicesFrom>[1][number];
const found = (id: string, more: Partial<Found> = {}) => ({ id, name: id, name_hi: "", village_unit: "", village_unit_hi: "", scores: null, is_me: false, under_18: false, ...more }) as Found;
const other = { id: "m2" } as unknown as Found["scores"];

test("somebody who never offered is chosen by name", () => {
  const [p] = choicesFrom([found("a")], []);
  assert.deepEqual([p.byName, p.asked, p.scores], [true, false, false]);
});

test("a request for this match is not lost by searching", () => {
  const offered = { id: "a", asked: true, scores: false } as Offered;
  assert.equal(choicesFrom([found("a")], [offered])[0], offered);
});

test("who scores another match is busy, but an admin may score several", () => {
  assert.equal(choicesFrom([found("a", { scores: other })], [])[0].scores, true);
  assert.equal(choicesFrom([found("a", { scores: other, is_me: true })], [])[0].scores, false);
});

test("whoever has the match already is not offered again", () => {
  assert.deepEqual(choicesFrom([found("a"), found("b")], [], "a").map((p) => p.id), ["b"]);
});
