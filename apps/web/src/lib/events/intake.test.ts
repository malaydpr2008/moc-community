import assert from "node:assert/strict";
import test from "node:test";

import {
  asIntakePrompts,
  buildReceiptShareText,
  buildVerificationShareText,
  checkCategoryEligibility,
  closingTime,
  computeAgeOn,
  computeCapCounts,
  hasPassed,
  intakeExtrasProblem,
  isCulturalModule,
  needsJoinForm,
  answerValue,
  readableIntakeAnswers,
  validateDobInput,
} from "./intake.ts";

test("validateDobInput accepts valid ISO and DD-MM-YYYY dates", () => {
  assert.deepEqual(validateDobInput("2014-11-19", "2026-12-20"), {
    valid: true,
    iso: "2014-11-19",
  });
  assert.deepEqual(validateDobInput("28/12/2018", "2026-12-20"), {
    valid: true,
    iso: "2018-12-28",
  });
  assert.deepEqual(validateDobInput(""), { valid: true, iso: null });
});

test("validateDobInput rejects impossible calendar dates and future dates", () => {
  assert.deepEqual(validateDobInput("31-09-2000", "2026-12-20"), {
    valid: false,
    iso: null,
    error: "invalid_date",
  });
  assert.deepEqual(validateDobInput("29/02/2021", "2026-12-20"), {
    valid: false,
    iso: null,
    error: "invalid_date",
  });
  assert.deepEqual(validateDobInput("2027-01-01", "2026-12-20"), {
    valid: false,
    iso: null,
    error: "future_date",
  });
});

test("computeAgeOn and checkCategoryEligibility distinguish hard mismatch vs missing DOB", () => {
  assert.equal(computeAgeOn("2001-07-07", "2027-01-02"), 25);
  assert.equal(computeAgeOn("1966-01-02", "2027-01-02"), 61);

  const senior = { age_min: 60, gender_filter: "FEMALE" };
  assert.deepEqual(checkCategoryEligibility({ age: 51, gender: "FEMALE", category: senior }), {
    eligible: false,
    hardMismatch: true,
    warnings: ["age_mismatch"],
  });
  assert.deepEqual(checkCategoryEligibility({ age: null, gender: "FEMALE", category: senior }), {
    eligible: false,
    hardMismatch: false,
    warnings: ["missing_dob"],
  });
  assert.deepEqual(checkCategoryEligibility({ age: 62, gender: "FEMALE", category: senior }), {
    eligible: true,
    hardMismatch: false,
    warnings: [],
  });
  assert.deepEqual(checkCategoryEligibility({ age: 62, gender: "", category: senior }), {
    eligible: false,
    hardMismatch: false,
    warnings: ["missing_gender"],
  });
  assert.deepEqual(checkCategoryEligibility({ age: 62, gender: "OTHER", category: senior }), {
    eligible: false,
    hardMismatch: false,
    warnings: ["missing_gender"],
  });
  assert.deepEqual(
    checkCategoryEligibility({ age: 62, gender: "PREFER_NOT_TO_SAY", category: senior }),
    {
      eligible: false,
      hardMismatch: false,
      warnings: ["missing_gender"],
    },
  );
  assert.deepEqual(checkCategoryEligibility({ age: 62, gender: "MALE", category: senior }), {
    eligible: false,
    hardMismatch: true,
    warnings: ["gender_mismatch"],
  });
});

test("WhatsApp share text builders stay concise, bilingual, and non-private", () => {
  const r = buildReceiptShareText({
    eventTitle: "Winter Meet",
    referenceCode: "REG-ABC123",
    status: "AUTO_ADDED",
    fullName: "Kiran Patel",
    villageUnit: "North Unit",
    activities: ["Solo Song"],
    statusUrl: "https://example.test/events/w/register/status",
    locale: "hi",
  });
  assert.ok(r.includes("REG-ABC123"));
  assert.ok(r.includes("सूची में जोड़ दिया गया"));

  const v = buildVerificationShareText({
    eventTitle: "Winter Meet",
    approvedEntries: 12,
    listUrl: "https://example.test/events/w",
    registerUrl: "https://example.test/events/w/register",
    platformLine: "Platform line",
    locale: "en",
    activities: [{ name: "Table", count: 8 }],
  });
  assert.ok(v.includes("Total entries: 12"));
  assert.ok(v.includes("Platform line\nView lists"));
  assert.ok(v.includes("/register"));
});

test("isCulturalModule classifies explicit flags and kind/template fallbacks", () => {
  assert.equal(isCulturalModule({ kind: "GAME", template_type: "SETS_POINTS" }), false);
  assert.equal(isCulturalModule({ kind: "CULTURAL", template_type: "GENERIC_SCORE" }), true);
  assert.equal(isCulturalModule({ kind: "OTHER", template_type: "WIN_DRAW_LOSS" }), true);
  assert.equal(isCulturalModule({ kind: "GAME", template_type: "JUDGE_RUBRIC" }), true);
  assert.equal(isCulturalModule({ kind: "GAME", template_type: "PARTICIPATION" }), true);
  assert.equal(isCulturalModule({ kind: "FUN", template_type: "PARTICIPATION" }), false);
  assert.equal(
    isCulturalModule({ kind: "GAME", template_type: "SETS_POINTS", is_cultural: true }),
    true,
  );
  assert.equal(
    isCulturalModule({ kind: "CULTURAL", template_type: "JUDGE_RUBRIC", is_cultural: false }),
    false,
  );
});

test("computeCapCounts counts distinct modules per bucket (Q1: A) and handles null unlimited caps", () => {
  const modules = [
    {
      id: "sport-1",
      kind: "GAME",
      template_type: "SETS_POINTS",
      categories: [{ id: "s1-a" }, { id: "s1-b" }],
    },
    {
      id: "sport-2",
      kind: "GAME",
      template_type: "WIN_DRAW_LOSS",
      categories: [{ id: "s2-a" }],
    },
    {
      id: "sport-3",
      kind: "GAME",
      template_type: "GENERIC_SCORE",
      categories: [{ id: "s3-a" }],
    },
    {
      id: "stage-1",
      kind: "CULTURAL",
      template_type: "JUDGE_RUBRIC",
      categories: [{ id: "c1-a" }, { id: "c1-b" }],
    },
    {
      id: "stage-2",
      kind: "OTHER",
      template_type: "PARTICIPATION",
      categories: [{ id: "c2-a" }],
    },
  ];

  // Two categories in sport-1 count as 1 distinct sport; one in sport-2 makes 2/2.
  const atLimit = computeCapCounts(modules, ["s1-a", "s1-b", "s2-a", "c1-a", "c1-b", "unknown"], {
    max_sports_per_person: 2,
    max_cultural_per_person: 1,
  });
  assert.deepEqual(atLimit, {
    sportsCount: 2,
    culturalCount: 1,
    sportsModuleIds: ["sport-1", "sport-2"],
    culturalModuleIds: ["stage-1"],
    sportsLimit: 2,
    culturalLimit: 1,
    sportsFull: true,
    culturalFull: true,
    sportsExceeded: false,
    culturalExceeded: false,
    totalCount: 3,
    totalLimit: null,
    totalFull: false,
    totalExceeded: false,
  });

  // Adding a 3rd distinct sport and 2nd distinct cultural event marks both exceeded.
  const exceeded = computeCapCounts(modules, ["s1-a", "s2-a", "s3-a", "c1-a", "c2-a"], {
    max_sports_per_person: 2,
    max_cultural_per_person: 1,
  });
  assert.equal(exceeded.sportsCount, 3);
  assert.equal(exceeded.culturalCount, 2);
  assert.equal(exceeded.sportsFull, true);
  assert.equal(exceeded.culturalFull, true);
  assert.equal(exceeded.sportsExceeded, true);
  assert.equal(exceeded.culturalExceeded, true);

  // Null caps (or omitted limits) mean unlimited.
  const together = computeCapCounts(modules, ["s1-a", "s2-a", "c1-a"], {
    max_sports_per_person: 2,
    max_cultural_per_person: 3,
    max_total_per_person: 3,
  });
  assert.equal(together.totalCount, 3);
  assert.equal(together.totalFull, true);
  assert.equal(together.totalExceeded, false);
  assert.equal(together.culturalFull, false);
  const tooMany = computeCapCounts(modules, ["s1-a", "s2-a", "c1-a", "c2-a"], {
    max_total_per_person: 3,
  });
  assert.equal(tooMany.totalExceeded, true);

  const unlimited = computeCapCounts(modules, ["s1-a", "s2-a", "s3-a", "c1-a", "c2-a"], {
    max_sports_per_person: null,
    max_cultural_per_person: null,
  });
  assert.equal(unlimited.sportsLimit, null);
  assert.equal(unlimited.culturalLimit, null);
  assert.equal(unlimited.sportsFull, false);
  assert.equal(unlimited.culturalFull, false);
  assert.equal(unlimited.sportsExceeded, false);
  assert.equal(unlimited.culturalExceeded, false);

  const omitted = computeCapCounts(modules, ["s1-a", "c1-a"]);
  assert.equal(omitted.sportsCount, 1);
  assert.equal(omitted.culturalCount, 1);
  assert.equal(omitted.sportsFull, false);
  assert.equal(omitted.culturalFull, false);
});

const samplePrompts = [
  { key: "style", label: "Style", label_hi: "शैली", kind: "text", required: true },
  {
    key: "size",
    label: "Size",
    label_hi: "नाप",
    kind: "choice",
    choices: [{ value: "s", label: "Small", label_hi: "छोटा" }],
  },
];

test("needsJoinForm is true only for unanswered questions and rules", () => {
  assert.equal(needsJoinForm("intake_prompt_required"), true);
  assert.equal(needsJoinForm("rules_declaration_required"), true);
  for (const code of ["closed", "full", "offline", "", null, undefined]) {
    assert.equal(needsJoinForm(code), false);
  }
});

test("intakeExtrasProblem names the first thing still missing", () => {
  const noRules = { required: false, accepted: false };
  assert.equal(intakeExtrasProblem(samplePrompts, {}, noRules), "promptRequiredError");
  assert.equal(intakeExtrasProblem(samplePrompts, { style: "  " }, noRules), "promptRequiredError");
  assert.equal(
    intakeExtrasProblem(samplePrompts, { style: "ok", size: "xl" }, noRules),
    "promptInvalidValueError",
  );
  assert.equal(
    intakeExtrasProblem(samplePrompts, { style: "x".repeat(201) }, noRules),
    "promptInvalidValueError",
  );
  assert.equal(
    intakeExtrasProblem(samplePrompts, { style: "ok" }, { required: true, accepted: false }),
    "rulesDeclarationRequiredError",
  );
  assert.equal(
    intakeExtrasProblem(samplePrompts, { style: "ok", size: "s" }, { required: true, accepted: true }),
    null,
  );
});

test("readableIntakeAnswers uses the reader's language and keeps unknown answers", () => {
  const answers = { style: "Folk", size: "s", removed_question: "kept", empty: "" };
  assert.deepEqual(readableIntakeAnswers("hi", samplePrompts, answers), [
    { key: "style", label: "शैली", value: "Folk" },
    { key: "size", label: "नाप", value: "छोटा" },
    { key: "removed_question", label: "removed_question", value: "kept" },
  ]);
  assert.equal(readableIntakeAnswers("en", samplePrompts, answers)[1].value, "Small");
  assert.deepEqual(readableIntakeAnswers("en", [], null), []);
});

test("asIntakePrompts ignores anything that is not a list of questions", () => {
  assert.deepEqual(asIntakePrompts(undefined), []);
  assert.deepEqual(asIntakePrompts([null, {}, samplePrompts[0]]), [samplePrompts[0]]);
});

test("hasPassed is false without a date", () => {
  const now = Date.parse("2026-12-21T10:00:00Z");
  assert.equal(hasPassed("2026-12-21T09:59:00Z", now), true);
  assert.equal(hasPassed("2026-12-21T10:01:00Z", now), false);
  assert.equal(hasPassed(null, now), false);
  assert.equal(hasPassed("not a date", now), false);
});

test("closingTime prefers the activity's own closing time over the event's", () => {
  const event = { entries_close_at: "2026-12-20T10:00:00Z" };
  assert.equal(closingTime({ entries_close_at: "2026-12-25T10:00:00Z" }, event), "2026-12-25T10:00:00Z");
  assert.equal(closingTime({ entries_close_at: null }, event), "2026-12-20T10:00:00Z");
  assert.equal(closingTime({}, null), null);
});

test("answerValue shows the chosen option's name in the reader's language, else the stored answer", () => {
  const chosen = { value: "l", value_label: "Large", value_label_hi: "बड़ा" };
  assert.equal(answerValue("en", chosen), "Large");
  assert.equal(answerValue("hi", chosen), "बड़ा");
  assert.equal(answerValue("hi", { value: "l", value_label: "Large", value_label_hi: "" }), "Large");
  assert.equal(answerValue("en", { value: "typed", value_label: "", value_label_hi: "" }), "typed");
  // A list saved on the phone before labels were sent.
  assert.equal(answerValue("en", { value: "l" }), "l");
});

test("fun games never count toward a limit", () => {
  const counts = computeCapCounts(
    [
      { id: "a", kind: "GAME", template_type: "SETS_POINTS", categories: [{ id: "a1" }] },
      { id: "b", kind: "FUN", template_type: "PARTICIPATION", categories: [{ id: "b1" }] },
      { id: "c", kind: "FUN", template_type: "GENERIC_SCORE", categories: [{ id: "c1" }] },
    ],
    ["a1", "b1", "c1"],
    { max_sports_per_person: 2, max_cultural_per_person: 1 },
  );
  assert.equal(counts.sportsCount, 1);
  assert.equal(counts.culturalCount, 0);
});
