import assert from "node:assert/strict";
import test from "node:test";

import {
  buildReceiptShareText,
  buildVerificationShareText,
  checkCategoryEligibility,
  computeAgeOn,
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
    locale: "en",
    activities: [{ name: "Table", count: 8 }],
  });
  assert.ok(v.includes("Total entries: 12"));
  assert.ok(v.includes("/register"));
});
