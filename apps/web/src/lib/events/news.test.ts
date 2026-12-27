import assert from "node:assert/strict";
import { test } from "node:test";

import type { NewsSubject, PunchLine } from "@moc-community/api-client";

import {
  afterSending,
  byDay,
  captionIn,
  draftFrom,
  EMPTY,
  emptyLanguages,
  fillLine,
  findStories,
  hasStory,
  headline,
  intoPlace,
  isHindi,
  lineParts,
  lineProblem,
  linesFor,
  missing,
  type NewsDraft,
  storyNow,
  tagOf,
  updatedAt,
  withFirst,
  withoutWinners,
} from "./news.ts";

const match: NewsSubject = {
  key: "match:m1",
  type: "match",
  id: "m1",
  title: "Asha Rao – Dev Patel",
  title_hi: "आशा राव – देव पटेल",
  round_label: "Final",
  round_label_hi: "फ़ाइनल",
  score: "2–1",
  at: null,
  told: false,
  photos: [],
  values: [
    { place: "winner", text: "Asha Rao", text_hi: "आशा राव" },
    { place: "game", text: "Chess", text_hi: "" },
  ],
  stories: [
    { kind: "WINNER", line: "2", heading: "The Chess title goes to Asha Rao", heading_hi: "Chess का खिताब आशा राव के नाम", body: "Asha won.", body_hi: "आशा जीतीं।" },
    { kind: "CLOSE", line: null, heading: "Asha Rao wins a close match", heading_hi: "आशा राव ने जीता कड़ा मुकाबला", body: "Asha won.", body_hi: "आशा जीतीं।" },
  ],
};
const line = (id: string, kind: PunchLine["kind"], text: string, text_hi: string): PunchLine => ({ id, kind, text, text_hi, in_use: true });
const LINES = [
  line("1", "WINNER", "{winner} wins {score}", "x"),
  line("2", "WINNER", "Well played, {winner}!", "शाबाश, {winner}!"),
  line("3", "WINNER", "Bravo!", "वाह!"),
  line("4", "MOMENT", "Smiles", "मुस्कान"),
];
const draft: NewsDraft = { kind: "WINNER", subject: match, own: {} };

test("a line gets its names in the reader's language", () => {
  assert.equal(fillLine("{winner} wins {game}!", match, "en"), "Asha Rao wins Chess!");
  assert.equal(fillLine("{winner} की जीत, {game}", match, "hi"), "आशा राव की जीत, Chess");
});

test("a line with an unknown name is not offered", () => {
  assert.equal(fillLine("{winner} wins {score}", match, "en"), null);
  assert.deepEqual(linesFor("WINNER", match, LINES)[0], { id: "2", line: "Well played, Asha Rao!", line_hi: "शाबाश, आशा राव!" });
  assert.deepEqual(linesFor("WINNER", null, LINES).map((l) => l.id), ["3"]);
  assert.deepEqual(linesFor("MOMENT", null, LINES).map((l) => l.line_hi), ["मुस्कान"]);
  assert.deepEqual(linesFor("", null, LINES), []);
});

test("the site writes the story, and a person changes what they want", () => {
  const ready = storyNow(draft, LINES);
  assert.equal(ready.heading, "The Chess title goes to Asha Rao");
  assert.equal(ready.line?.id, "2");
  assert.deepEqual(ready.siteWords, ["heading", "heading_hi", "body", "body_hi"]);

  const changed = storyNow({ ...draft, line: "3", own: { heading: "Asha, at last!", body: "" } }, LINES);
  assert.deepEqual([changed.heading, changed.heading_hi, changed.body], ["Asha, at last!", "Chess का खिताब आशा राव के नाम", ""]);
  assert.deepEqual(changed.siteWords, ["heading_hi", "body_hi"]);
  assert.equal(changed.line?.line, "Bravo!");
  // No line at all, and none that is not there any more.
  assert.equal(storyNow({ ...draft, line: "" }, LINES).line, null);
  assert.equal(storyNow({ ...draft, line: "9" }, LINES).line, null);
  assert.equal(storyNow({ ...draft, kind: "CLOSE" }, LINES).heading, "Asha Rao wins a close match");
  assert.deepEqual(storyNow({ kind: "MOMENT", subject: null, own: { heading: "Rain" } }, LINES).siteWords, []);
});

test("what is missing is said, and a ready story can go as it is", () => {
  const lack = (more: Partial<NewsDraft>, photo = false) => {
    const now = { ...draft, ...more };
    return missing(now, storyNow(now, LINES), photo);
  };
  assert.equal(lack({}), null);
  assert.equal(missing(EMPTY, storyNow(EMPTY, LINES), true), "subject");
  assert.equal(lack({ subject: null }), "subject");
  const moment = { kind: "MOMENT", subject: null } as const;
  assert.equal(lack(moment), "photo");
  assert.equal(lack(moment, true), "heading");
  assert.equal(lack({ ...moment, line: "4" }, true), null);
  assert.equal(lack({ ...moment, line: "4" }), "photo");
  assert.equal(lack({ ...moment, own: { heading_hi: "बारिश" } }), null);
  // The heading that the site suggests needs a photo, or words of a person.
  const suggested: NewsSubject["stories"][number] = { kind: "MOMENT", line: null, heading: "A moment from Chess", heading_hi: "Chess का एक पल", body: "", body_hi: "" };
  const game: Partial<NewsDraft> = { kind: "MOMENT", subject: { ...match, type: "game", stories: [suggested] } };
  assert.deepEqual([lack(game), lack(game, true), lack({ ...game, own: { body: "What a noise!" } })], ["photo", null, null]);
  const notice = { kind: "NOTICE", subject: null } as const;
  assert.equal(lack(notice), "heading");
  assert.equal(lack({ ...notice, own: { body: "Hall 2" } }), "heading");
  assert.equal(lack({ ...notice, own: { heading: "  " } }), "heading");
  assert.equal(lack({ ...notice, own: { heading: "Late" } }), null);
});

test("a language that is empty is named", () => {
  const words = { heading: "", heading_hi: "", body: "", body_hi: "" };
  assert.deepEqual(emptyLanguages(words), []);
  assert.deepEqual(emptyLanguages({ ...words, heading: "Rain", heading_hi: "बारिश" }), []);
  assert.deepEqual(emptyLanguages({ ...words, heading: "Rain" }), ["hi"]);
  assert.deepEqual(emptyLanguages({ ...words, heading: "Rain", heading_hi: "बारिश", body_hi: "कल" }), ["en"]);
  assert.deepEqual(emptyLanguages({ ...words, heading: "Rain", body_hi: "कल" }), ["en", "hi"]);
});

test("Hindi goes to its place", () => {
  assert.equal(isHindi("आशा की जीत, Chess"), true);
  assert.equal(isHindi("Asha की जीत goes on"), false);
  assert.equal(isHindi("21–15"), false);
  assert.deepEqual(intoPlace({ heading: "बारिश", body: "Hall 2" }), { heading_hi: "बारिश", body: "Hall 2" });
  assert.deepEqual(intoPlace({ heading: "बारिश", heading_hi: "धूप" }), { heading: "बारिश", heading_hi: "धूप" });
  assert.deepEqual(captionIn(" The final "), { caption: "The final", caption_hi: "" });
  assert.deepEqual(captionIn("फ़ाइनल"), { caption: "", caption_hi: "फ़ाइनल" });
});

test("a story is found by a name in either language, by its game and its round", () => {
  for (const typed of ["", "asha", "देव", "CHESS final", "फ़ाइनल आशा"]) assert.equal(findStories([match], typed).length, 1, typed);
  assert.deepEqual(findStories([match], "asha semi"), []);
});

test("what was kept on the phone comes back, and nothing else", () => {
  assert.deepEqual(draftFrom(JSON.stringify({ ...draft, line: "3" })), { ...draft, line: "3" });
  for (const kept of [null, "", "{", "{}", '{"kind":"OLD"}']) assert.deepEqual(draftFrom(kept), EMPTY);
  assert.deepEqual(draftFrom('{"kind":"MOMENT","subject":"m1","heading":"x"}').subject, null);
});

test("the heading is large, and the line stands below it", () => {
  assert.deepEqual(headline({ heading: "", line: "A", line_hi: "अ" }, "hi"), { title: "अ", small: "" });
  assert.deepEqual(headline({ heading: " Mine ", line: "A", line_hi: "अ" }, "en"), { title: "Mine", small: "A" });
  assert.deepEqual(headline({ heading: "Mine", heading_hi: "मेरा" }, "hi"), { title: "मेरा", small: "" });
  assert.equal(headline({ heading: "Mine", heading_hi: "" }, "hi").title, "Mine");
});

test("above the headline stands the game", () => {
  const kindOf = (kind: string) => kind.toLowerCase();
  const about = (kind: PunchLine["kind"], game = "Chess") => tagOf({ kind, game, game_hi: "शतरंज" }, "en", kindOf);
  assert.deepEqual([about("WINNER"), about("COMING"), about("NOTICE")], ["Chess", "coming: Chess", "notice: Chess"]);
  assert.equal(tagOf({ kind: "REPORT", game: "", game_hi: "" }, "hi", kindOf), "report");
});

test("a correction is told when people may have read the story before", () => {
  const posted_at = "2027-01-02T10:00:00Z";
  assert.equal(updatedAt({ posted_at, corrected_at: null }), "");
  assert.equal(updatedAt({ posted_at, corrected_at: "2027-01-02T10:09:00Z" }), "");
  assert.equal(updatedAt({ posted_at, corrected_at: "2027-01-02T10:10:00Z" }), "2027-01-02T10:10:00Z");
});

test("news stands by day, and the night belongs to the evening before", () => {
  const post = (id: string, posted_at: string) => ({ id, posted_at });
  // 1 in the night, 10 in the evening, and noon of the day before, in India.
  const posts = [post("c", "2027-01-02T19:30:00Z"), post("b", "2027-01-02T16:30:00Z"), post("a", "2027-01-01T06:30:00Z")];
  assert.deepEqual(byDay(posts).map((d) => [d.day, d.posts.map((p) => p.id).join("")]), [["2027-01-02", "cb"], ["2027-01-01", "a"]]);
  assert.deepEqual(byDay([]), []);
  assert.deepEqual(withFirst(posts, posts[2]).map((p) => p.id), ["a", "c", "b"]);
  assert.deepEqual(withFirst(posts, null).map((p) => p.id), ["c", "b", "a"]);
});

test("the winners of a day are told once", () => {
  const group = (game: string, part = "") => ({ category_id: "g", game, game_hi: "", group: part, group_hi: part && "बच्चे", first: [] });
  const winners = [group("Net game", "Juniors"), group("Songs")];
  assert.equal(withoutWinners("Matches decided: 9.\nNet game (Juniors): Asha\nSongs: Ravi", winners), "Matches decided: 9.");
  assert.equal(withoutWinners("Net game (बच्चे): आशा\nकल फिर मिलेंगे।", winners), "कल फिर मिलेंगे।");
  // What a person wrote stays.
  assert.equal(withoutWinners("Songs all night long.", winners), "Songs all night long.");
});

test("a match leads to its story when somebody has won, or before it begins", () => {
  const match = (status: "SCHEDULED" | "IN_PROGRESS" | "COMPLETED" | "WALKOVER" | "CANCELLED", winner: string | null = null, sideB: string | null = "b") =>
    hasStory({ status, winner_registration_id: winner, side_a_registration_id: "a", side_b_registration_id: sideB });
  assert.deepEqual([match("COMPLETED", "a"), match("WALKOVER", "a"), match("SCHEDULED")], [true, true, true]);
  // A draw, a match that is on, one without its players yet, and one that is not played.
  assert.deepEqual([match("COMPLETED"), match("IN_PROGRESS"), match("SCHEDULED", null, null), match("CANCELLED")], [false, false, false, false]);
});

test("a new line is checked before it is saved", () => {
  assert.equal(lineProblem("WINNER", "{winner} wins", ""), "both_languages");
  assert.equal(lineProblem("WINNER", "{winer} wins", "{winer}"), "unknown_place");
  assert.equal(lineProblem("WINNER", "{winner wins", "{winner}"), "unknown_place");
  assert.equal(lineProblem("STAGE", "{winner} wins", "{winner} जीते"), "unknown_place");
  assert.equal(lineProblem("REPORT", "{game} today", "आज {game}"), "unknown_place");
  assert.equal(lineProblem("WINNER", "{winner} wins", "जीत"), "places_differ");
  assert.equal(lineProblem("WINNER", "{game}: {winner}", "{winner}, {game}"), null);
  assert.deepEqual(lineParts("Bravo {winner}!"), [
    { place: false, text: "Bravo " },
    { place: true, text: "winner" },
    { place: false, text: "!" },
  ]);
});

test("news is only given up when the server refuses it", () => {
  assert.equal(afterSending(201, undefined), "sent");
  assert.equal(afterSending(200, undefined), "sent");
  assert.equal(afterSending(0, undefined), "stop");
  assert.equal(afterSending(401, undefined), "stop");
  assert.equal(afterSending(403, undefined), "stop");
  assert.equal(afterSending(429, undefined), "stop");
  assert.equal(afterSending(502, undefined), "later");
  assert.deepEqual(afterSending(403, "forbidden"), { refused: "forbidden" });
  assert.deepEqual(afterSending(409, "result_missing"), { refused: "result_missing" });
  assert.deepEqual(afterSending(400, undefined), { refused: "failed" });
});
