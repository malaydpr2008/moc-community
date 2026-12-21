import assert from "node:assert/strict";
import test from "node:test";

import {
  formatCategoryOptionLabel,
  groupCategoriesByActivity,
  type NamedActivityOption,
  type NamedCategoryOption,
} from "./category-options.ts";

const ACTIVITIES: NamedActivityOption[] = [
  { id: "mod-1", name: "Game Alpha", name_hi: "खेल अल्फा" },
  { id: "mod-2", name: "Game Beta", name_hi: "" },
];

const CATEGORIES: NamedCategoryOption[] = [
  { id: "cat-b1", module_id: "mod-2", name: "Open Singles", name_hi: "ओपन एकल" },
  { id: "cat-a1", module_id: "mod-1", name: "Open Singles", name_hi: "ओपन एकल" },
  { id: "cat-a2", module_id: "mod-1", name: "Junior Singles", name_hi: "" },
];

test("formatCategoryOptionLabel pairs bilingual activity and category names with fallback", () => {
  const byId = new Map(ACTIVITIES.map((a) => [a.id, a]));

  assert.equal(formatCategoryOptionLabel("en", CATEGORIES[1], byId), "Game Alpha — Open Singles");
  assert.equal(formatCategoryOptionLabel("hi", CATEGORIES[1], byId), "खेल अल्फा — ओपन एकल");
  // Missing Hindi on activity falls back to English activity name while keeping Hindi group name.
  assert.equal(formatCategoryOptionLabel("hi", CATEGORIES[0], byId), "Game Beta — ओपन एकल");
  // Missing Hindi on category falls back to English category name while keeping Hindi activity name.
  assert.equal(formatCategoryOptionLabel("hi", CATEGORIES[2], byId), "खेल अल्फा — Junior Singles");
  // Unknown activity falls back to category name alone.
  assert.equal(
    formatCategoryOptionLabel("en", { id: "cat-x", module_id: "unknown", name: "Solo", name_hi: "" }, byId),
    "Solo",
  );
});

test("groupCategoriesByActivity groups identical category names under their activity in activity order", () => {
  const enGroups = groupCategoriesByActivity("en", CATEGORIES, ACTIVITIES);
  assert.equal(enGroups.length, 2);
  assert.equal(enGroups[0].activityId, "mod-1");
  assert.equal(enGroups[0].activityLabel, "Game Alpha");
  assert.deepEqual(
    enGroups[0].options.map((o) => o.fullLabel),
    ["Game Alpha — Open Singles", "Game Alpha — Junior Singles"],
  );
  assert.equal(enGroups[1].activityId, "mod-2");
  assert.equal(enGroups[1].activityLabel, "Game Beta");
  assert.deepEqual(
    enGroups[1].options.map((o) => o.fullLabel),
    ["Game Beta — Open Singles"],
  );

  const hiGroups = groupCategoriesByActivity("hi", CATEGORIES, ACTIVITIES);
  assert.equal(hiGroups[0].activityLabel, "खेल अल्फा");
  assert.equal(hiGroups[0].options[0].fullLabel, "खेल अल्फा — ओपन एकल");
});
