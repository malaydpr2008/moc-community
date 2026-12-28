import assert from "node:assert/strict";
import { test } from "node:test";

import { byRank, hasFirst, namesTogether, rankIsFull, samePlaces, tablePlaces, tapRank, type PlaceRow } from "./places.ts";

const taps = (...all: [string, number][]) => all.reduce<PlaceRow[]>((rows, [id, rank]) => tapRank(rows, id, rank), []);
const seen = (rows: readonly PlaceRow[]) => rows.map((r) => `${r.rank}${r.id}`).sort().join(" ");

test("one tap gives a place, the same tap takes it back, another number moves the name", () => {
  assert.equal(seen(taps(["a", 1], ["b", 2], ["c", 3])), "1a 2b 3c");
  assert.equal(seen(taps(["a", 1], ["b", 2], ["a", 1])), "2b");
  assert.equal(seen(taps(["a", 1], ["b", 2], ["a", 3])), "2b 3a");
});

test("two people may share a place, and at most four", () => {
  const shared = taps(["a", 1], ["b", 1], ["c", 2]);
  assert.equal(seen(shared), "1a 1b 2c");
  const four = taps(["a", 3], ["b", 3], ["c", 3], ["d", 3]);
  assert.equal(rankIsFull(four, 3), true);
  assert.equal(seen(tapRank(four, "e", 3)), "3a 3b 3c 3d");
  // Whoever is already there can still be taken back or moved.
  assert.equal(seen(tapRank(four, "a", 3)), "3b 3c 3d");
  assert.equal(seen(tapRank(four, "a", 1)), "1a 3b 3c 3d");
});

test("a remark from before stays with the name", () => {
  const rows = [{ id: "a", rank: 2, note: "11.8 s" }];
  assert.deepEqual(tapRank(rows, "a", 1), [{ id: "a", rank: 1, note: "11.8 s" }]);
  assert.deepEqual(rows, [{ id: "a", rank: 2, note: "11.8 s" }]);
});

test("somebody has to be first", () => {
  assert.equal(hasFirst(taps(["a", 2], ["b", 3])), false);
  assert.equal(hasFirst(taps(["a", 2], ["b", 1])), true);
});

test("whoever is level on everything has the same number in the table", () => {
  const places = (...why: string[]) => tablePlaces(why.map((tie_break) => ({ tie_break }))).join(" ");
  assert.equal(places("", "", ""), "1 2 3");
  assert.equal(places("name", "", ""), "1 1 3");
  assert.equal(places("", "name", "name", ""), "1 2 2 2");
  // What decided counts: the match between the two, or the organizers.
  assert.equal(places("between", "lot", ""), "1 2 3");
  assert.equal(places(), "");
});

test("names stand together as the language says it", () => {
  assert.equal(namesTogether("en", ["Asha", "Bela", "Chand"]), "Asha, Bela and Chand");
  assert.equal(namesTogether("hi", ["आशा", "बेला"]), "आशा और बेला");
});

test("the order of the taps says nothing", () => {
  assert.equal(samePlaces(taps(["a", 1], ["b", 2]), taps(["b", 2], ["a", 1])), true);
  assert.equal(samePlaces(taps(["a", 1]), taps(["a", 2])), false);
  assert.equal(samePlaces([], []), true);
});

test("the names by place in one line", () => {
  const name = (id: string) => ({ a: "Asha", b: "Bela", c: "Chand" })[id] ?? "";
  assert.deepEqual(byRank(taps(["c", 3], ["a", 1], ["b", 3]), name), [
    { rank: 1, names: ["Asha"] },
    { rank: 3, names: ["Chand", "Bela"] },
  ]);
  assert.deepEqual(byRank(taps(["gone", 1]), name), []);
});
