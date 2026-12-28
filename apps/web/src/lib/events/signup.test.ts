import assert from "node:assert/strict";
import { test } from "node:test";

import {
  addKeptEntry,
  askedDetails,
  draftHasAnswers,
  draftKey,
  fittingGames,
  forgetDrafts,
  keepKnownChoices,
  missingDetails,
  newChoice,
  parseDraft,
  parseKeptEntries,
  teamPlayerNames,
} from "./signup.ts";

test("player names come from lines, commas and numbered lists, once each, without the captain", () => {
  assert.deepEqual(teamPlayerNames("1. Asha Rao\n2) Two\n two , Three\n\n", "asha  rao"), [
    "Two",
    "Three",
  ]);
});

test("age and gender are asked only when a chosen group depends on them", () => {
  const none = { fatherName: "", villageUnit: "", phone: "", submittedByPhone: "", age: null, gender: "" };
  assert.deepEqual(missingDetails(none, [{}]), ["father_or_spouse_name", "village_unit", "phone"]);
  const known = { ...none, fatherName: "F", villageUnit: "V", submittedByPhone: "9" };
  assert.deepEqual(missingDetails(known, [{}]), []);
  assert.deepEqual(missingDetails(known, [{ age_max: 14 }, { gender_filter: "FEMALE" }]), [
    "age",
    "gender",
  ]);
  assert.deepEqual(missingDetails({ ...known, gender: "OTHER" }, [{ gender_filter: "MALE" }]), [
    "gender",
  ]);
});

test("a draft comes back whole; old or damaged ones are ignored", () => {
  const draft = {
    savedAt: 1_000,
    key: "k",
    form: { fullName: "Asha" },
    onBehalf: true,
    who: "OTHER" as const,
    childId: "c1",
    selected: { a0: newChoice("SOLO"), gone: newChoice("SOLO") },
    answers: { a: { q: "x" } },
    rules: { a: true },
  };
  const back = parseDraft(JSON.stringify(draft), 2_000);
  assert.deepEqual(back, draft);
  assert.deepEqual(Object.keys(keepKnownChoices(back!.selected, new Set(["a0"]))), ["a0"]);
  assert.equal(parseDraft(JSON.stringify(draft), 1_000 + 15 * 86_400_000), null);
  assert.equal(parseDraft("{", 0), null);
  const old = { savedAt: 1, key: "k", form: {}, forSelf: true };
  assert.equal(parseDraft(JSON.stringify(old), 2)?.who, "SELF");
  assert.equal(parseDraft(JSON.stringify({ ...old, forSelf: false, who: "?" }), 2)?.who, "");
  assert.equal(parseDraft(null), null);
  assert.equal(draftHasAnswers({ form: { a: " " }, selected: {} }), false);
  assert.equal(draftHasAnswers(draft), true);
});

test("sign-ups kept on the phone are listed once, newest first", () => {
  const one = { number: "REG-1", name: "A" };
  const two = { number: "REG-2", name: "B" };
  const list = addKeptEntry(addKeptEntry(addKeptEntry([], one), two), one);
  assert.deepEqual(list.map((i) => i.number), ["REG-1", "REG-2"]);
  assert.deepEqual(parseKeptEntries(JSON.stringify(list)), list);
  assert.deepEqual(parseKeptEntries("[1,{}]"), []);
  // Kept by an old version of the site: anything else in it is dropped.
  assert.deepEqual(parseKeptEntries('[{"number":"REG-1","token":"old","name":"A"}]'), [one]);
});

test("only fitting groups are offered; the others come with their reason", () => {
  const men = { id: "men", gender_filter: "MALE" };
  const women = { id: "women", gender_filter: "FEMALE" };
  const kids = { id: "kids", age_max: 14 };
  const all = { id: "all" };
  const modules = [
    { id: "a", categories: [men, women, all] },
    { id: "b", categories: [kids] },
    { id: "c", categories: [all], intake_state: "CLOSED" },
  ];
  const ids = (r: ReturnType<typeof fittingGames<(typeof modules)[number]["categories"][number], (typeof modules)[number]>>) => [
    r.games.map((g) => [g.mod.id, ...g.groups.map((c) => c.id)].join(" ")),
    r.others.map((o) => `${o.mod.id} ${o.group.id} ${o.reason}`),
  ];
  assert.deepEqual(ids(fittingGames(modules, { age: 30, gender: "FEMALE" }, new Set(["women"]))), [
    ["a all"],
    ["a men gender", "a women entered", "b kids age", "c all closed"],
  ]);
  assert.deepEqual(ids(fittingGames(modules, { age: 9, gender: "OTHER" })), [
    ["a all", "b kids"],
    ["a men ask", "a women ask", "c all closed"],
  ]);
});

test("a member is asked only for what the card lacks and a group needs", () => {
  assert.deepEqual(askedDetails(["phone", "age", "gender"], [{ gender_filter: "MALE" }]), ["phone", "gender"]);
  assert.deepEqual(askedDetails([], [{ age_max: 14 }]), []);
});

test("somebody who leaves takes the unsent answers of every event along, and nothing else", () => {
  const kept = new Map([
    [draftKey("cup"), "{}"],
    ["moc:follows:cup", "[]"],
    [draftKey("fair"), "{}"],
  ]);
  forgetDrafts({
    get length() {
      return kept.size;
    },
    key: (i) => [...kept.keys()][i] ?? null,
    removeItem: (key) => void kept.delete(key),
  });
  assert.deepEqual([...kept.keys()], ["moc:follows:cup"]);
});
