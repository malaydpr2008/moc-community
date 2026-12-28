import assert from "node:assert/strict";
import { test } from "node:test";

import type { LiveItem } from "@moc-community/api-client";

import { firstBoard, mineFirst, nextBoard, ofGame, scoreRow, withoutOver, type Slot } from "./board.ts";

const item = (id: string, more: Partial<LiveItem> = {}): LiveItem =>
  ({ kind: "match", id, category_id: `c-${id}`, module_name: "Game", place: "", score_payload: {}, ...more }) as LiveItem;
const scored = (id: string, more: Partial<LiveItem> = {}) => item(id, { score_payload: { score_a: 1, score_b: 0 }, ...more });
const stage = (id: string, group: string) => item(id, { kind: "performance", category_id: group });
const keys = (slots: readonly Slot[]) => slots.map((s) => s.key);
const nobody = () => false;
const MIN = 60_000;

test("own games first, then those with a score, then the others, then the stage", () => {
  const live = [
    stage("p1", "s1"),
    item("plain"),
    scored("court-10", { place: "Court 10" }),
    scored("court-2", { place: "Court 2" }),
    item("own"),
  ];
  assert.deepEqual(keys(firstBoard(live, (i) => i.id === "own")), ["own", "court-2", "court-10", "plain", "stage-s1"]);
  // Known a moment later, own games go up and nothing else moves.
  assert.deepEqual(keys(mineFirst(firstBoard(live, nobody), (i) => i.id === "own")), ["own", "court-2", "court-10", "plain", "stage-s1"]);
});

test("the page of a game has only its own matches, and what comes next today", () => {
  const now = new Date("2027-01-02T05:00:00Z");
  const at = (scheduled_at: string | null) => ({ module_slug: "net", scheduled_at });
  const feed = {
    version: "v1",
    live: [item("a", { module_slug: "net" }), item("b", { module_slug: "board" })],
    just_finished: [item("c", { module_slug: "board" }), item("d", { module_slug: "net" })],
    up_next: [
      item("no-time", at(null)),
      item("late", at("2027-01-02T04:30:00Z")),
      item("tonight", at("2027-01-02T20:00:00Z")),
      item("tomorrow", at("2027-01-03T05:00:00Z")),
      item("other", { module_slug: "board", scheduled_at: "2027-01-02T06:00:00Z" }),
    ],
  };
  const here = ofGame(feed, "net", now);
  const ids = (items: readonly LiveItem[]) => items.map((i) => i.id);
  assert.deepEqual([ids(here.live), ids(here.just_finished), here.version], [["a"], ["d"], "v1"]);
  // Half past one at night still belongs to this day. A match without a time is not "next".
  assert.deepEqual(ids(here.up_next), ["late", "tonight"]);
  assert.deepEqual(ofGame({ up_next: undefined }, "net", now), { live: [], just_finished: [], up_next: [] });
});

test("the order stays when a score begins, and the stage keeps its row for the next performer", () => {
  const before = firstBoard([scored("a"), item("b"), stage("p1", "s1")], nobody);
  const after = nextBoard(before, [stage("p2", "s1"), scored("b"), scored("a")], [], nobody, 0);
  assert.deepEqual(keys(after), ["a", "b", "stage-s1"]);
  assert.equal(after[2].item.id, "p2");
  // Two at the same time in one programme are two rows.
  assert.deepEqual(keys(firstBoard([stage("p1", "s1"), stage("p2", "s1")], nobody)), ["stage-s1", "p2"]);
});

test("a finished game stays with its last score, and a new one takes its place only after a while", () => {
  const start = firstBoard([scored("a"), scored("b")], nobody);
  const end = scored("a", { score_payload: { score_a: 5, score_b: 4 }, winner_side: "A" });
  const over = nextBoard(start, [scored("b"), scored("c")], [end], nobody, 10 * MIN);
  assert.deepEqual(keys(over), ["a", "b", "c"]);
  assert.deepEqual(over[0], { key: "a", item: end, over: 10 * MIN });
  // Later the server names only newer results: what was seen as over stays so.
  const later = nextBoard(over, [scored("b"), scored("c"), scored("d")], [], nobody, 13 * MIN);
  assert.deepEqual(keys(later), ["d", "b", "c"]);
  assert.deepEqual(keys(withoutOver(over)), ["b", "c"]);
});

test("what was started by mistake leaves the board, and what is opened again is on again", () => {
  const start = firstBoard([scored("a"), scored("b")], nobody);
  assert.deepEqual(keys(nextBoard(start, [scored("b")], [], nobody, MIN)), ["b"]);
  const over = nextBoard(start, [scored("b")], [scored("a")], nobody, MIN);
  assert.equal(nextBoard(over, [scored("a"), scored("b")], [], nobody, 2 * MIN)[0].over, 0);
});

test("an own game that begins goes to the top", () => {
  const mine = (i: LiveItem) => i.id.startsWith("own");
  const start = firstBoard([scored("own1"), scored("a")], mine);
  assert.deepEqual(keys(nextBoard(start, [scored("own1"), scored("a"), scored("own2")], [], mine, MIN)), ["own1", "own2", "a"]);
  assert.deepEqual(keys(nextBoard([], [scored("a"), scored("own1")], [], mine, MIN)), ["own1", "a"]);
});

test("sets: the sets won appear after the first set, and a finished match shows only them", () => {
  const first = { rally_setup: {}, sets: [], live: { set: 1, a: 12, b: 7 } };
  assert.deepEqual(scoreRow(first), {
    heads: [{ word: "setN", n: 1 }],
    sides: [[{ text: "12", now: true }], [{ text: "7", now: true }]],
  });
  const third = { rally_setup: {}, sets: [{ a: 25, b: 20 }, { a: 20, b: 25 }], sets_won_a: 1, sets_won_b: 1, live: { set: 3, a: 7, b: 10 } };
  assert.deepEqual(scoreRow(third), {
    heads: [{ word: "sets" }, { word: "setN", n: 3 }],
    sides: [
      [{ text: "1", now: false }, { text: "7", now: true }],
      [{ text: "1", now: false }, { text: "10", now: true }],
    ],
  });
  const end = { sets: [{ a: 25, b: 20 }, { a: 25, b: 9 }], sets_won_a: 2, sets_won_b: 0 };
  assert.deepEqual(scoreRow(end, true), { heads: [{ word: "over" }], sides: [[{ text: "2", now: false }], [{ text: "0", now: false }]] });
});

test("innings: the overs and the color belong to the side that bats now", () => {
  const first = { innings: [{ side: "A", runs: 61, wickets: 2, overs: "6.3" }] };
  assert.deepEqual(scoreRow(first), { heads: [{ word: "overs", overs: "6.3" }], sides: [[{ text: "61/2", now: true }], [null]] });
  const typed = { innings: [{ side: "B", runs: 90, wickets: 9, overs: "20.0" }, { side: "A", runs: 12, wickets: 0, overs: "1.4" }] };
  assert.deepEqual(scoreRow(typed), {
    heads: [{ word: "overs", overs: "1.4" }],
    sides: [[{ text: "12/0", now: true }], [{ text: "90/9", now: false }]],
  });
  const told = { ...typed, live: { batting_side: "B" } };
  assert.deepEqual(scoreRow(told)?.heads, [{ word: "overs", overs: "20.0" }]);
  assert.deepEqual(scoreRow(typed, true)?.sides[0], [{ text: "12/0", now: false }]);
});

test("points have no word over them until the end, and a game without points has no row", () => {
  assert.deepEqual(scoreRow({ score_a: 2, score_b: 3 })?.heads, [null]);
  assert.deepEqual(scoreRow({ score_a: 2, score_b: 3 }, true)?.heads, [{ word: "over" }]);
  assert.equal(scoreRow({ summary: "Rain" }), null);
});
