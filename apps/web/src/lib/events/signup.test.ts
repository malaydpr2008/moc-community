import assert from "node:assert/strict";
import { test } from "node:test";

import {
  addKeptInvoice,
  draftHasAnswers,
  keepKnownChoices,
  missingDetails,
  newChoice,
  parseDraft,
  parseKeptInvoices,
  signupFees,
  teamPlayerNames,
} from "./signup.ts";

const game = (id: string, fee: number, basis = "PER_ACTIVITY", groups = 1) => ({
  id,
  entry_fee_amount: fee,
  effective_fee_billing_basis: basis,
  categories: Array.from({ length: groups }, (_, i) => ({ id: `${id}${i}` })),
});

test("two games of 100 and a free one make 200", () => {
  const fees = signupFees([game("a", 100), game("b", 100), game("c", 0)], {
    a0: newChoice("SOLO"),
    b0: newChoice("SOLO"),
    c0: newChoice("SOLO"),
  });
  assert.equal(fees.total, 200);
  assert.deepEqual(fees.lines.map((l) => l.amount), [100, 100, 0]);
});

test("singles and doubles of one game are one fee, unless the fee is for each group", () => {
  const both = { a0: newChoice("SOLO"), a1: newChoice("DOUBLES") };
  assert.equal(signupFees([game("a", 100, "PER_ACTIVITY", 2)], both).total, 100);
  assert.equal(signupFees([game("a", 100, "PER_ENTRY", 2)], both).total, 200);
});

test("a team of 11 is 1,100 and the person signing up owes only their own 100", () => {
  const names = Array.from({ length: 10 }, (_, i) => `${i + 1}. Player ${i + 2}`).join("\n");
  const team = { ...newChoice("TEAM"), team_mode: "HAVE_TEAM" as const, team_players: names };
  const fees = signupFees([game("a", 100)], { a0: team }, "Cap Tain");
  assert.equal(fees.total, 100);
  assert.deepEqual(fees.lines[0].team, { players: 11, total: 1100 });
  assert.deepEqual(signupFees([game("a", 100, "PER_TEAM")], { a0: team }).lines[0].team, {
    players: 11,
    total: 100,
  });
});

test("someone honored owes nothing, and their team still pays for the others", () => {
  const names = "Two\nThree";
  const team = { ...newChoice("TEAM"), team_mode: "HAVE_TEAM" as const, team_players: names };
  const chosen = { a0: team, b0: newChoice("SOLO"), c0: newChoice("SOLO") };
  const games = [game("a", 100), game("b", 100), game("c", 0)];
  const fees = signupFees(games, chosen, "One", true);
  assert.equal(fees.total, 0);
  assert.deepEqual(fees.lines.map((l) => l.noFee), [true, true, false]);
  assert.deepEqual(fees.lines[0].team, { players: 3, total: 200 });
  const perTeam = signupFees([game("a", 100, "PER_TEAM")], { a0: team }, "One", true);
  assert.equal(perTeam.lines[0].team?.total, 100);
});

test("a named partner makes a pair of 200; looking for one does not", () => {
  const named = { ...newChoice("DOUBLES"), partner_mode: "NAMED" as const, partner_name: "Two" };
  assert.equal(signupFees([game("a", 100)], { a0: named }).lines[0].team?.total, 200);
  assert.equal(signupFees([game("a", 100)], { a0: newChoice("DOUBLES") }).lines[0].team, null);
});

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
    forSelf: false,
    selected: { a0: newChoice("SOLO"), gone: newChoice("SOLO") },
    answers: { a: { q: "x" } },
    rules: { a: true },
  };
  const back = parseDraft(JSON.stringify(draft), 2_000);
  assert.deepEqual(back, draft);
  assert.deepEqual(Object.keys(keepKnownChoices(back!.selected, new Set(["a0"]))), ["a0"]);
  assert.equal(parseDraft(JSON.stringify(draft), 1_000 + 15 * 86_400_000), null);
  assert.equal(parseDraft("{", 0), null);
  assert.equal(parseDraft(null), null);
  assert.equal(draftHasAnswers({ form: { a: " " }, selected: {} }), false);
  assert.equal(draftHasAnswers(draft), true);
});

test("sign-ups kept on the phone are listed once, newest first", () => {
  const one = { number: "REG-1", name: "A" };
  const two = { number: "REG-2", name: "B" };
  const list = addKeptInvoice(addKeptInvoice(addKeptInvoice([], one), two), one);
  assert.deepEqual(list.map((i) => i.number), ["REG-1", "REG-2"]);
  assert.deepEqual(parseKeptInvoices(JSON.stringify(list)), list);
  assert.deepEqual(parseKeptInvoices("[1,{}]"), []);
  // Kept before invoices needed signing in: the secret of the old link is dropped.
  assert.deepEqual(parseKeptInvoices('[{"number":"REG-1","token":"old","name":"A"}]'), [one]);
});
