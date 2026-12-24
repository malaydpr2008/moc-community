import assert from "node:assert/strict";
import { test } from "node:test";

import type { MatchToScore } from "@moc-community/api-client";

import { askedFor, fitsScorer, giveAnswer, scoringOfAdmin, scoringOfVolunteer } from "./scoring.ts";

const ravi = { id: "r", name: "Ravi", name_hi: "" };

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
  assert.deepEqual(giveAnswer(409, { code: "plays_then" }), { kind: "sure", why: "plays_then" });
  assert.deepEqual(giveAnswer(409, { code: "request_gone" }), { kind: "left" });
  // One match at a time: there is no "all the same", only the way to the other match.
  assert.deepEqual(giveAnswer(409, { code: "scores_other", other_id: "m1", other: null }), { kind: "busy", otherId: "m1", other: null });
  assert.deepEqual(giveAnswer(409, { code: "already_done" }), { kind: "gone" });
  assert.deepEqual(giveAnswer(0, null), { kind: "problem", code: "offline" });
  assert.deepEqual(giveAnswer(403, { code: "forbidden" }), { kind: "problem", code: "denied" });
  // Taken back a moment ago, and nobody has it now.
  assert.deepEqual(giveAnswer(409, { code: "changed" }), { kind: "problem", code: "failed" });
});

test("the filters of the schedule show what an admin has to answer", () => {
  const news = scoringOfAdmin({
    items: [
      { id: "has", scorer: ravi, asked: 0 },
      { id: "wanted", scorer: null, asked: 2 },
      { id: "free", scorer: null, asked: 0 },
      { id: "late", scorer: ravi, asked: 1 },
    ],
    no_match: 3,
  });
  const fit = (by: "" | "asked" | "free") => ["has", "wanted", "free", "late", "over"].filter((id) => fitsScorer(news, id, by));
  assert.deepEqual(fit("asked"), ["wanted"]);
  assert.deepEqual(fit("free"), ["wanted", "free"]);
  assert.equal(fit("").length, 5);
  assert.equal(askedFor(news), 1);
  assert.equal(news.noMatch, 3);
  // Before the server has answered, or for visitors, the filter hides nothing.
  assert.equal(fitsScorer(null, "over", "free"), true);
  assert.equal(askedFor(null), 0);
});

test("a volunteer sees what is free and what they asked for, without names", () => {
  const match = (id: string, asked_by_me: boolean, asked_by_others: boolean) => ({ id, asked_by_me, asked_by_others }) as MatchToScore;
  const news = scoringOfVolunteer({ practice: false, approved: true, may_ask: false, mine: [], free: [match("a", true, true), match("b", false, false)], somebody_else: false });
  assert.deepEqual(news.items.get("a"), { scorer: null, asked: 2, mine: true });
  assert.equal(news.mayAsk, false);
  assert.equal(fitsScorer(news, "b", "free"), true);
  assert.equal(fitsScorer(news, "taken", "free"), false);
});
