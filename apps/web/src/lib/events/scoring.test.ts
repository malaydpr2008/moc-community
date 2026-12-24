import assert from "node:assert/strict";
import { test } from "node:test";

import type { ControlItem, ControlPlace, MatchToScore } from "@moc-community/api-client";

import { askedFor, canHaveScorer, findToScore, forScorers, giveAnswer, hasNextHere, withoutScorer } from "./scoring.ts";

const ravi = { id: "r", name: "Ravi", name_hi: "" };
const item = (id: string, more: Partial<ControlItem> = {}) =>
  ({ id, kind: "MATCH", sides_known: true, scorer: null, asked: 0, ...more }) as ControlItem;
const place = (...items: ControlItem[]) => ({ key: "c1", items }) as unknown as ControlPlace;

test("the second admin is told who has the match, never only an error", () => {
  const body = { code: "already_given", holder: ravi, given_by: null, given_at: "2027-01-02T04:00:00Z", next_item: "m2" };
  assert.deepEqual(giveAnswer(409, body), {
    kind: "taken",
    holder: ravi,
    givenBy: null,
    givenAt: "2027-01-02T04:00:00Z",
    nextItem: "m2",
  });
  assert.equal(giveAnswer(409, { ...body, code: "changed" }).kind, "taken");
});

test("other answers have a way on too", () => {
  assert.deepEqual(giveAnswer(409, { code: "busy_then" }), { kind: "sure", why: "busy_then" });
  assert.deepEqual(giveAnswer(409, { code: "already_done" }), { kind: "gone" });
  assert.deepEqual(giveAnswer(0, null), { kind: "problem", code: "offline" });
  assert.deepEqual(giveAnswer(403, { code: "forbidden" }), { kind: "problem", code: "denied" });
  // Taken back a moment ago, and nobody has it now.
  assert.deepEqual(giveAnswer(409, { code: "changed" }), { kind: "problem", code: "failed" });
});

test("only matches and races with known sides need a scorer", () => {
  assert.equal(canHaveScorer(item("a", { sides_known: false })), false);
  assert.equal(canHaveScorer(item("a", { kind: "PERFORMANCE" })), false);
  assert.equal(canHaveScorer(item("a", { kind: "RACE" })), true);
  const places = [place(item("a", { scorer: ravi }), item("b")), place(item("c", { sides_known: false }))];
  assert.equal(withoutScorer(places), 1);
  assert.equal(askedFor(places), 0);
  assert.equal(askedFor([place(item("a", { asked: 2 }), item("b", { asked: 1, scorer: ravi }), item("c"))]), 1);
  assert.deepEqual(forScorers(places, "all").map((p) => p.items.length), [2]);
});

test("the next matches here are offered only when there is a free one", () => {
  assert.equal(hasNextHere(place(item("a"), item("b")), "a"), true);
  assert.equal(hasNextHere(place(item("a"), item("b", { scorer: ravi })), "a"), false);
  assert.equal(hasNextHere(place(item("a"), item("b")), "b"), false);
});

test("a volunteer finds a match by a name, a game or a place", () => {
  const match = (id: string, more: Partial<MatchToScore>) =>
    ({ id, game: "Net game", game_hi: "नेट खेल", place: "Court 1", place_hi: "", side_a: "Asha", side_b: "Ravi", ...more }) as MatchToScore;
  const all = [match("a", {}), match("b", { side_b: "Sita", place: "Court 2" })];
  const ids = (text: string) => findToScore(all, text).map((m) => m.id);
  assert.deepEqual(ids("  "), ["a", "b"]);
  assert.deepEqual(ids("sita"), ["b"]);
  assert.deepEqual(ids("COURT 1 asha"), ["a"]);
  assert.deepEqual(ids("नेट"), ["a", "b"]);
  assert.deepEqual(ids("nobody"), []);
});
