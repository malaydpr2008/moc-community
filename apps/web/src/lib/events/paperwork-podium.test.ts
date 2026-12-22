import assert from "node:assert/strict";
import test from "node:test";

import {
  buildJudgeCopyPages,
  categoryFormatLabel,
  clampBlankCount,
  clampJudgeCopies,
  extractRubricCriteria,
  formatPaperworkDate,
  formatPaperworkDateRange,
  formatPaperworkDateTime,
  matchesBilingualParticipantSearch,
  normalizeUniqueIds,
  paperworkText,
  pl,
  templateScorecardTitle,
  validatePodiumPlaces,
} from "../../components/domain/events/paperwork/paperwork-types.ts";

test("paperworkText and pl render EN, HI, and bilingual modes independently of UI locale", () => {
  assert.equal(paperworkText("en", "North Unit", "उत्तरी इकाई"), "North Unit");
  assert.equal(paperworkText("hi", "North Unit", "उत्तरी इकाई"), "उत्तरी इकाई");
  assert.equal(
    paperworkText("both", "North Unit", "उत्तरी इकाई"),
    "North Unit / उत्तरी इकाई",
  );
  assert.equal(paperworkText("both", "Same Label", "Same Label"), "Same Label");
  assert.equal(paperworkText("hi", "Only English", ""), "Only English");
  assert.equal(paperworkText("en", "", "केवल हिंदी"), "केवल हिंदी");
  assert.equal(paperworkText("both", "", ""), "");
  assert.equal(pl("both", "Slot #", "क्रम"), "Slot # / क्रम");
});

test("formatPaperworkDate, formatPaperworkDateRange, and formatPaperworkDateTime handle EN/HI/both", () => {
  assert.match(formatPaperworkDate("en", "2026-12-28"), /28 Dec 2026/);
  assert.match(formatPaperworkDate("hi", "2026-12-28"), /28 दिस/);
  assert.match(formatPaperworkDate("both", "2026-12-28"), /28 Dec 2026 \/ .*28 दिस/);
  assert.equal(formatPaperworkDate("en", ""), "");

  const range = formatPaperworkDateRange("en", "2026-12-28", "2026-12-29");
  assert.match(range, /28 Dec – 29 Dec 2026/);
  assert.equal(
    formatPaperworkDateRange("en", "2026-12-28", "2026-12-28"),
    formatPaperworkDate("en", "2026-12-28"),
  );
  assert.equal(formatPaperworkDateRange("both", null, null), "");

  const dt = formatPaperworkDateTime("en", "2026-12-28T13:30:00Z");
  assert.match(dt, /28 Dec 2026/);
  assert.match(dt, /7:00/);
  assert.equal(formatPaperworkDateTime("en", "not-a-date"), "not-a-date");
});

test("extractRubricCriteria parses configured criteria and falls back safely", () => {
  const parsed = extractRubricCriteria({
    criteria: [
      { key: "rhythm", label: "Rhythm", label_hi: "ताल", max_score: 15, weight: 2 },
      { name: "Expression", max: 10 },
    ],
  });
  assert.equal(parsed.length, 2);
  assert.deepEqual(parsed[0], {
    key: "rhythm",
    label: "Rhythm",
    label_hi: "ताल",
    max_score: 15,
    weight: 2,
  });
  assert.equal(parsed[1]?.label, "Expression");
  assert.equal(parsed[1]?.max_score, 10);

  const fallback = extractRubricCriteria({});
  assert.equal(fallback.length, 1);
  assert.equal(fallback[0]?.key, "overall");
  assert.equal(fallback[0]?.max_score, 10);
});

test("templateScorecardTitle and categoryFormatLabel use template-derived labels only", () => {
  assert.equal(templateScorecardTitle("SETS_POINTS", "en"), "Sets & Points Scorecard");
  assert.equal(templateScorecardTitle("WIN_DRAW_LOSS", "en"), "Win / Draw / Loss Scorecard");
  assert.equal(templateScorecardTitle("CRICKET_INNINGS", "en"), "Innings Scorecard");
  assert.equal(templateScorecardTitle("CRICKET_INNINGS", "hi"), "पारी स्कोरकार्ड");
  assert.equal(templateScorecardTitle("GENERIC_SCORE", "en"), "Match Scorecard");

  assert.equal(categoryFormatLabel("KNOCKOUT", "en"), "Knockout");
  assert.equal(categoryFormatLabel("ROUND_ROBIN", "en"), "Round Robin");
  assert.equal(categoryFormatLabel("GROUPS_KNOCKOUT", "en"), "Groups + Knockout");
  assert.equal(categoryFormatLabel("DIRECT_PODIUM", "en"), "Direct Podium / Heats");
  assert.equal(categoryFormatLabel("DIRECT_PODIUM", "hi"), "सीधा पोडियम / हीट्स");
  assert.equal(categoryFormatLabel("MANUAL", "en"), "Manual / Open");
});

test("matchesBilingualParticipantSearch matches EN name, HI name, villages, and serial number", () => {
  const sample = {
    display_name: "Aarav Sharma",
    display_name_hi: "आरव शर्मा",
    village_unit: "North Zone",
    village_unit_hi: "उत्तरी क्षेत्र",
    serial_no: 7,
  };
  assert.equal(matchesBilingualParticipantSearch(sample, ""), true);
  assert.equal(matchesBilingualParticipantSearch(sample, "aarav"), true);
  assert.equal(matchesBilingualParticipantSearch(sample, "आरव"), true);
  assert.equal(matchesBilingualParticipantSearch(sample, "north"), true);
  assert.equal(matchesBilingualParticipantSearch(sample, "उत्तरी"), true);
  assert.equal(matchesBilingualParticipantSearch(sample, "#7"), true);
  assert.equal(matchesBilingualParticipantSearch(sample, "7"), true);
  assert.equal(matchesBilingualParticipantSearch(sample, "south"), false);
});

test("validatePodiumPlaces allows partial podiums, ties up to 4 per rank / 12 total, and rejects invalid inputs", () => {
  // Partial podium: 1st and 2nd only, omitting 3rd
  const partial = validatePodiumPlaces([
    { rank: 1, registration_id: "r1", result_note: " 11.8s " },
    { rank: 2, registration_id: "r2", result_note: "" },
    { rank: 3, registration_id: "" },
  ]);
  assert.equal(partial.ok, true);
  if (partial.ok) {
    assert.deepEqual(partial.places, [
      { rank: 1, registration_id: "r1", result_note: "11.8s" },
      { rank: 2, registration_id: "r2", result_note: "" },
    ]);
  }

  // Max tied winners (4 per rank x 3 ranks = 12 total)
  const twelve = Array.from({ length: 12 }, (_, idx) => ({
    rank: (Math.floor(idx / 4) + 1) as 1 | 2 | 3,
    registration_id: `reg-${idx + 1}`,
    result_note: idx % 4 === 0 ? "Joint" : "",
  }));
  assert.equal(validatePodiumPlaces(twelve).ok, true);

  // Empty list rejected
  assert.deepEqual(validatePodiumPlaces([]), { ok: false, code: "empty" });
  assert.deepEqual(
    validatePodiumPlaces([{ rank: 1, registration_id: "   " }]),
    { ok: false, code: "empty" },
  );

  // Duplicate registration across ranks rejected
  assert.deepEqual(
    validatePodiumPlaces([
      { rank: 1, registration_id: "r1" },
      { rank: 2, registration_id: "r1" },
    ]),
    { ok: false, code: "duplicate" },
  );

  // 5 tied winners in same rank rejected
  assert.deepEqual(
    validatePodiumPlaces([
      { rank: 3, registration_id: "a" },
      { rank: 3, registration_id: "b" },
      { rank: 3, registration_id: "c" },
      { rank: 3, registration_id: "d" },
      { rank: 3, registration_id: "e" },
    ]),
    { ok: false, code: "max_per_rank" },
  );

  // Over 12 total rejected
  assert.deepEqual(
    validatePodiumPlaces([...twelve, { rank: 1, registration_id: "extra" }]),
    { ok: false, code: "max_total" },
  );

  // Invalid rank rejected
  assert.deepEqual(
    validatePodiumPlaces([{ rank: 4, registration_id: "r1" }]),
    { ok: false, code: "invalid_rank" },
  );

  // result_note over 120 chars rejected
  assert.deepEqual(
    validatePodiumPlaces([
      { rank: 1, registration_id: "r1", result_note: "x".repeat(121) },
    ]),
    { ok: false, code: "note_too_long" },
  );
});

test("blank_count, judge_copies, Judge 1..N pagination, and UUID deduplication helpers normalize safely", () => {
  assert.equal(clampBlankCount(-5), 0);
  assert.equal(clampBlankCount(4.9), 4);
  assert.equal(clampBlankCount(120), 50);
  assert.equal(clampBlankCount(Number.NaN), 0);

  assert.equal(clampJudgeCopies(0), 1);
  assert.equal(clampJudgeCopies(3.7), 3);
  assert.equal(clampJudgeCopies(25), 10);
  assert.equal(clampJudgeCopies(Number.NaN), 1);

  assert.deepEqual(buildJudgeCopyPages(3), [
    { judgeNumber: 1, totalCopies: 3 },
    { judgeNumber: 2, totalCopies: 3 },
    { judgeNumber: 3, totalCopies: 3 },
  ]);

  assert.deepEqual(normalizeUniqueIds(["a", "b", " a ", "", "c", "b"]), ["a", "b", "c"]);
});
