import assert from "node:assert/strict";
import { test } from "node:test";

import type { NewsSubject, PunchLine } from "@moc-community/api-client";

import { afterSending, fillLine, headline, lineParts, lineProblem, linesFor, missing, subjectsFor, type NewsDraft } from "./news.ts";

const match: NewsSubject = {
  type: "match",
  id: "m1",
  title: "Asha Rao – Dev Patel",
  title_hi: "आशा राव – देव पटेल",
  round_label: "Final",
  round_label_hi: "फ़ाइनल",
  walkover: false,
  values: [
    { place: "winner", text: "Asha Rao", text_hi: "आशा राव" },
    { place: "game", text: "Chess", text_hi: "" },
  ],
};
const line = (id: string, kind: PunchLine["kind"], text: string, text_hi: string): PunchLine => ({ id, kind, text, text_hi, in_use: true });

test("a line gets its names in the reader's language", () => {
  assert.equal(fillLine("{winner} wins {game}!", match, "en"), "Asha Rao wins Chess!");
  assert.equal(fillLine("{winner} की जीत, {game}", match, "hi"), "आशा राव की जीत, Chess");
});

test("a line with an unknown name is not offered", () => {
  assert.equal(fillLine("{winner} wins {score}", match, "en"), null);
  const lines = [line("1", "WINNER", "{winner} wins {score}", "x"), line("2", "WINNER", "Well played, {winner}!", "x"), line("3", "MOMENT", "Smiles", "x")];
  assert.deepEqual(linesFor("WINNER", match, lines, "en"), [{ id: "2", text: "Well played, Asha Rao!" }]);
  assert.deepEqual(linesFor("WINNER", null, lines, "en"), []);
  assert.deepEqual(linesFor("MOMENT", null, lines, "en"), [{ id: "3", text: "Smiles" }]);
});

test("a match nobody played was not a close one", () => {
  const walkover = { ...match, id: "m2", walkover: true };
  const stage = { ...match, id: "p1", type: "performance" as const };
  assert.deepEqual(subjectsFor("CLOSE", [match, walkover, stage]).map((s) => s.id), ["m1"]);
  assert.deepEqual(subjectsFor("WINNER", [match, walkover, stage]).map((s) => s.id), ["m1", "m2"]);
  assert.deepEqual(subjectsFor("STAGE", [match, walkover, stage]).map((s) => s.id), ["p1"]);
  assert.deepEqual(subjectsFor("NOTICE", [match]), []);
});

test("news needs a photo; a notice needs words instead", () => {
  const draft: NewsDraft = { kind: "WINNER", subject: null, line: "1", heading: "", body: "", hasPhoto: false };
  assert.equal(missing(draft), "subject");
  assert.equal(missing({ ...draft, subject: match }), "photo");
  assert.equal(missing({ ...draft, subject: match, hasPhoto: true }), null);
  assert.equal(missing({ ...draft, subject: match, hasPhoto: true, line: null }), "line");
  assert.equal(missing({ ...draft, kind: "NOTICE" }), "words");
  assert.equal(missing({ ...draft, kind: "NOTICE", body: "  " }), "words");
  assert.equal(missing({ ...draft, kind: "NOTICE", heading: "Late" }), null);
});

test("the own heading is the large one", () => {
  assert.deepEqual(headline({ heading: "", line: "A", line_hi: "अ" }, "hi"), { title: "अ", small: "" });
  assert.deepEqual(headline({ heading: " Mine ", line: "A", line_hi: "अ" }, "en"), { title: "Mine", small: "A" });
});

test("a new line is checked before it is saved", () => {
  assert.equal(lineProblem("WINNER", "{winner} wins", ""), "both_languages");
  assert.equal(lineProblem("WINNER", "{winer} wins", "{winer}"), "unknown_place");
  assert.equal(lineProblem("WINNER", "{winner wins", "{winner}"), "unknown_place");
  assert.equal(lineProblem("STAGE", "{winner} wins", "{winner} जीते"), "unknown_place");
  assert.equal(lineProblem("WINNER", "{winner} wins", "जीत"), "places_differ");
  assert.equal(lineProblem("WINNER", "{game}: {winner}", "{winner}, {game}"), null);
  assert.deepEqual(lineParts("Bravo {winner}!"), [
    { place: false, text: "Bravo " },
    { place: true, text: "winner" },
    { place: false, text: "!" },
  ]);
});

test("news waiting on the phone is only given up when the server refuses it", () => {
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
