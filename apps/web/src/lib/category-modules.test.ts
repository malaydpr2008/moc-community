import assert from "node:assert/strict";
import test from "node:test";

import {
  buildModuleSignature,
  combineModuleNames,
  generateCombinations,
  type CategoryModuleLite,
} from "./category-modules.ts";

const singles: CategoryModuleLite = {
  id: "f1",
  dimension: "FORMAT",
  slug: "singles",
  name: "Singles",
  name_hi: "एकल",
  entry_type: "SOLO",
  gender: "",
  age_min: null,
  age_max: null,
  is_default_neutral: false,
};

const doubles: CategoryModuleLite = {
  id: "f2",
  dimension: "FORMAT",
  slug: "doubles",
  name: "Doubles",
  name_hi: "युगल",
  entry_type: "DOUBLES",
  gender: "",
  age_min: null,
  age_max: null,
  is_default_neutral: false,
};

const men: CategoryModuleLite = {
  id: "g1",
  dimension: "GROUP",
  slug: "men",
  name: "Men",
  name_hi: "पुरुष",
  entry_type: "",
  gender: "MALE",
  age_min: null,
  age_max: null,
  is_default_neutral: false,
};

const women: CategoryModuleLite = {
  id: "g2",
  dimension: "GROUP",
  slug: "women",
  name: "Women",
  name_hi: "महिलाएँ",
  entry_type: "",
  gender: "FEMALE",
  age_min: null,
  age_max: null,
  is_default_neutral: false,
};

const allAges: CategoryModuleLite = {
  id: "a1",
  dimension: "AGE_TIER",
  slug: "all-ages",
  name: "All Ages",
  name_hi: "सभी आयु",
  entry_type: "",
  gender: "",
  age_min: null,
  age_max: null,
  is_default_neutral: true,
};

const u16: CategoryModuleLite = {
  id: "a2",
  dimension: "AGE_TIER",
  slug: "under-16",
  name: "Under 16",
  name_hi: "16 वर्ष से कम",
  entry_type: "",
  gender: "",
  age_min: null,
  age_max: 15,
  is_default_neutral: false,
};

test("combineModuleNames omits neutral default when combined with other modules", () => {
  const res = combineModuleNames(doubles, men, allAges);
  assert.equal(res.name, "Men Doubles");
  assert.equal(res.nameHi, "पुरुष युगल");

  const withAge = combineModuleNames(singles, women, u16);
  assert.equal(withAge.name, "Under 16 Women Singles");
  assert.equal(withAge.nameHi, "16 वर्ष से कम महिलाएँ एकल");

  const neutralOnly = combineModuleNames(null, null, allAges);
  assert.equal(neutralOnly.name, "All Ages");
});

test("buildModuleSignature sorts dimension keys canonically", () => {
  assert.equal(
    buildModuleSignature(doubles, men, allAges),
    "age:all-ages|format:doubles|group:men",
  );
  assert.equal(buildModuleSignature(singles, null, u16), "age:under-16|format:singles");
});

test("generateCombinations creates cartesian preview and flags existing signatures", () => {
  const existing = new Set(["age:all-ages|format:singles|group:men"]);
  const combos = generateCombinations({
    formats: [singles, doubles],
    groups: [men, women],
    ageTiers: [allAges],
    existingSignatures: existing,
  });
  assert.equal(combos.length, 4);
  assert.equal(combos.find((c) => c.name === "Men Singles")?.alreadyExists, true);
  assert.equal(combos.find((c) => c.name === "Men Doubles")?.entryType, "DOUBLES");
  assert.equal(combos.find((c) => c.name === "Women Singles")?.alreadyExists, false);
});
