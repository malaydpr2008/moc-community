import assert from "node:assert/strict";
import { test } from "node:test";

import type { MatchScorecard } from "@moc-community/api-client";

import { previewOf, resultLine, sideOf, wordsOf } from "./match-words.ts";

type Match = Partial<MatchScorecard["match"]>;
const page = (match: Match): MatchScorecard =>
  ({ match: { side_a_name: "Reds", side_b_name: "Blues", status: "COMPLETED", winner_side: "A", ...match }, side_a_name_hi: "लाल", side_b_name_hi: "" }) as MatchScorecard;
const say = (key: string, values: Record<string, string | number> = {}) => [key, ...Object.values(values)].join(" ");
const line = (match: Match, locale = "en") => resultLine(page(match), locale, say);

test("a side has the name of the reader's language", () => {
  const side = (match: Match, one: "A" | "B", locale: string) => sideOf(page(match), one, locale, say);
  assert.equal(side({}, "A", "hi"), "लाल");
  assert.equal(side({}, "B", "hi"), "Blues");
  assert.equal(side({ side_a_name: "A1" }, "A", "en"), "Group A · 1st place");
  assert.equal(side({ side_b_name: "TBD" }, "B", "hi"), "live.tbd");
});

test("how a match ended", () => {
  const sets = { sets: [{ a: 25, b: 20 }], sets_won_a: 1, sets_won_b: 2 };
  assert.equal(line({ score_payload: sets, winner_side: "B" }), "rally.wonSets Blues 2 1");
  const text = { result_text: "Reds won by 6 wickets" };
  assert.equal(line({ score_payload: text }), "scorecard.result.byWickets Reds 6");
  assert.equal(line({ score_payload: text }, "hi"), "scorecard.result.byWickets लाल 6");
  assert.equal(line({ score_payload: { result_text: "Reds won by 12 runs" } }), "scorecard.result.byRuns Reds 12");
  // Words of the server are English only.
  assert.equal(line({ score_payload: { result_text: "Reds won the super over" } }), "Reds won the super over");
  assert.equal(line({ score_payload: { result_text: "Reds won the super over" } }, "hi"), "findMatch.won लाल");
  assert.equal(line({ is_draw: true, winner_side: "" }), "scorecard.result.tie");
  assert.equal(line({ score_payload: { no_result: true }, winner_side: "" }), "scorecard.result.noResult");
  assert.equal(line({ score_payload: null }), "findMatch.won Reds");
});

test("the winner of a match that the other side did not play is named too", () => {
  assert.equal(line({ status: "WALKOVER", winner_side: "B", score_payload: { summary: "Walkover" } }), "findMatch.won Blues");
});

test("nobody has won while a match goes on", () => {
  assert.equal(line({ status: "IN_PROGRESS", winner_side: "", score_payload: { sets: [{ a: 3, b: 2 }], sets_won_a: 0, sets_won_b: 0 } }), "");
  assert.equal(line({ status: "SCHEDULED", winner_side: "", score_payload: null }), "");
});

test("the preview of a link", () => {
  const about = { module_name: "Tug", module_name_hi: "रस्सा", category_name: "Juniors", round_label: "Final", round_label_hi: "फ़ाइनल" };
  const text = (match: Match, locale = "en", words = "") => previewOf({ ...page({ ...about, ...match }), words, festival_title: "Mela", festival_title_hi: "मेला" }, locale, say);
  const sets = { sets: [{ a: 25, b: 20 }, { a: 25, b: 9 }], sets_won_a: 2, sets_won_b: 0, summary: "2–0 (25-20, 25-9)" };
  assert.equal(text({ score_payload: sets }), "rally.wonSets Reds 2 0 · 25–20, 25–9 · Tug Juniors, Final · Mela");
  assert.equal(text({ score_payload: { summary: "By a rope" } }, "hi", "By a rope"), "findMatch.won लाल · By a rope · रस्सा Juniors, फ़ाइनल · मेला");
  // It stays in the message, so a score that changes is not in it.
  assert.equal(text({ status: "IN_PROGRESS", winner_side: "", score_payload: { ...sets, sets_won_b: 1 } }), "Tug Juniors, Final · Mela");
  assert.equal(text({ status: "SCHEDULED", winner_side: "", score_payload: null }), "Tug Juniors, Final · Mela");
  assert.equal(text({ status: "CANCELLED", winner_side: "", score_payload: null }), "events.matchStatus.CANCELLED · Tug Juniors, Final · Mela");
  // The words of the server for this are English only.
  assert.equal(text({ status: "WALKOVER", score_payload: { summary: "Walkover — Reds" } }), "findMatch.won Reds · coverage.stopped · Tug Juniors, Final · Mela");
  assert.equal(wordsOf(page({ status: "WALKOVER" }), say), "coverage.stopped");
});
