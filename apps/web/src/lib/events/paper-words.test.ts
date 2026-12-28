import assert from "node:assert/strict";
import test from "node:test";

import {
  codeWords,
  linesOf,
  nameOf,
  paperClock,
  paperDates,
  paperDay,
  paperLongDay,
  paperWhen,
  roundText,
  sideText,
  words,
} from "./paper-words.ts";

const EVENT = { slug: "fair", title: "Village fair", title_hi: "गाँव का मेला", start_date: "2027-01-02", end_date: "2027-01-03" };

test("a sheet is in English, in Hindi, or in both", () => {
  assert.equal(words("en")("Winner", "विजेता"), "Winner");
  assert.equal(words("hi")("Winner", "विजेता"), "विजेता");
  assert.equal(words("both")("Winner", "विजेता"), "विजेता / Winner");
  // A name that exists in one language only is never missing.
  assert.equal(words("hi")("Asha", ""), "Asha");
  assert.equal(nameOf("en", { name: "", name_hi: "आशा" }), "आशा");
  assert.equal(nameOf("both", undefined), "");
  assert.deepEqual([linesOf("en"), linesOf("both")], [["en"], ["hi", "en"]]);
});

test("dates and times stand once, also on a sheet in both languages", () => {
  const at = "2027-01-02T05:00:00Z";
  assert.equal(paperDates("both", EVENT), paperDates("en", EVENT));
  assert.match(paperDates("en", EVENT), /2 Jan – 3 Jan 2027/);
  assert.equal(paperDay("en", at), "Sat\u00a02\u00a0Jan");
  // Only between the day and the time a line may end.
  assert.match(paperWhen("en", at), /^Sat\u00a02\u00a0Jan, 10:30\u00a0am$/i);
  assert.equal(paperClock("hi", at), "सुबह\u00a010:30\u00a0बजे");
  // Shortly before midnight at Greenwich it is already the next day here.
  assert.equal(paperDay("en", "2027-01-02T20:00:00Z"), "Sun\u00a03\u00a0Jan");
  assert.deepEqual([paperWhen("en", null), paperClock("en", ""), paperDay("hi", undefined)], ["", "", ""]);
  assert.match(paperLongDay("en", "2027-01-02"), /Saturday,? 2 January/);
  assert.match(paperLongDay("both", "2027-01-02"), /^शनिवार.* \/ Saturday/);
});

test("a side is a name, or the match that decides it", () => {
  assert.deepEqual(sideText("both", { side_a_name: "Asha", side_a_name_hi: "आशा" }, "a"), { text: "आशा / Asha", known: true });
  assert.deepEqual(sideText("both", { side_b_from: 2 }, "b"), { text: "मैच\u00a02 का विजेता / Winner of match\u00a02", known: false });
  assert.deepEqual(sideText("en", undefined, "a"), { text: "", known: false });
});

test("a round without a name has its number", () => {
  const round = (round_label: string, round_label_hi = "") => ({ round_label, round_label_hi, round_number: 2 });
  assert.equal(roundText("hi", round("")), "राउंड 2");
  assert.equal(roundText("both", round("Final", "फ़ाइनल")), "फ़ाइनल / Final");
  assert.equal(roundText("hi", round("Final")), "Final");
});

test("beside a code stands what it opens", () => {
  const game = { name: "Net", name_hi: "नेट" };
  assert.deepEqual(codeWords("en", "matches", game), {
    name: "Net",
    opens: "This code opens the page of Net: who plays, live scores and the winners.",
    behind: "who plays, live scores and the winners",
  });
  assert.equal(codeWords("hi", "race", game).opens, "इस कोड से नेट का पेज खुलता है: कौन भाग ले रहा है और कौन जीता।");
  // One group of a game is named too.
  assert.match(codeWords("en", "matches", game, { name: "Women", name_hi: "महिला" }).opens, /page of Net, Women:/);
  assert.match(codeWords("en", "event", { name: "Village fair" }).opens, /live scores, results, the schedule, photos and news/);
});
