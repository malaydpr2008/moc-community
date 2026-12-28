import assert from "node:assert/strict";
import { test } from "node:test";

import { byWords, groupFromPeople, newPartnerName, othersWhoLook, partnerAsked, partnerFound } from "./partner.ts";

const people = [
  { id: "1", full_name: "Asha Example", full_name_hi: "आशा", village_unit: "North" },
  { id: "2", full_name: "Example Asha", village_unit: "South" },
  { id: "3", full_name: "Bela Example", village_unit: null },
];

test("people are found by name in both languages and by village, and not when they are in the group", () => {
  assert.deepEqual(partnerFound(people, "asha", new Set()).free.map((p) => p.id), ["1", "2"]);
  assert.deepEqual(partnerFound(people, "  asha  south", new Set()).free.map((p) => p.id), ["2"]);
  assert.deepEqual(partnerFound(people, "आशा", new Set()).free.map((p) => p.id), ["1"]);
  const example = partnerFound(people, "example", new Set(["1", "2"]));
  assert.deepEqual([example.free.map((p) => p.id), example.here.map((p) => p.id)], [["3"], ["2", "1"]]);
  assert.deepEqual(partnerFound(people, " ", new Set()), { free: [], here: [] });
});

test("a family name written in another way still finds the person by the first name", () => {
  assert.deepEqual(partnerFound(people, "Bela Exampel", new Set()).free.map((p) => p.id), ["3"]);
  assert.deepEqual(byWords(["Bela Example", "Isabela Trial"], "bela other", (n) => n), ["Bela Example"]);
  assert.deepEqual(byWords(["Bela Example"], "belax", (n) => n), []);
});

test("who else looks in the group of an entry", () => {
  const row = (registration_id: string, more = {}) => ({
    registration_id, entry_type: "DOUBLES", category_id: "g", needs_partner: true, is_locked_for_draw: false, status: "REGISTERED", members: [{}], ...more,
  });
  const rows = [
    row("1"), row("2"), row("3", { status: "CHECKED_IN" }), row("4", { category_id: "h" }), row("5", { needs_partner: false }),
    row("6", { is_locked_for_draw: true }), row("7", { status: "WITHDRAWN" }), row("8", { members: [{}, {}] }),
  ];
  assert.deepEqual(othersWhoLook(rows, rows[0]).map((r) => r.registration_id), ["2", "3"]);
  assert.deepEqual(othersWhoLook(rows, row("9", { entry_type: "SINGLES" })), []);
  assert.deepEqual(othersWhoLook(rows, null), []);
});

test("a request with a partner's name is answered by a pair while the player still looks", () => {
  const request = (proposed_changes: Record<string, unknown>, more = {}) => ({
    status: "PENDING", is_locked_for_draw: false, registration_id: "e1" as string | null, proposed_changes, current_live_values: { needs_partner: true } as Record<string, unknown>, ...more,
  });
  assert.deepEqual(partnerAsked(request({ partner_name: " Bela  Example " })), { entry: "e1", wish: "Bela Example", only: true });
  assert.equal(partnerAsked(request({ partner_name: "Bela", phone: "1" }))?.only, false);
  assert.equal(partnerAsked(request({ phone: "1" })), null);
  assert.equal(partnerAsked(request({ partner_name: "Bela", category_id: "h" })), null);
  assert.equal(partnerAsked(request({ partner_name: "Bela" }, { registration_id: null })), null);
  assert.equal(partnerAsked(request({ partner_name: "Bela" }, { is_locked_for_draw: true })), null);
  assert.equal(partnerAsked(request({ partner_name: "Bela" }, { status: "APPROVED" })), null);
  assert.equal(partnerAsked(request({ partner_name: "Bela" }, { current_live_values: { needs_partner: false } })), null);
});

test("a new name is tidied, and one letter is no name", () => {
  assert.equal(newPartnerName("  Chetan   Trial "), "Chetan Trial");
  assert.equal(newPartnerName("C"), "");
});

test("the others who look in the same group, without the person", () => {
  const game = (group_id: string, looking_entry: string | null = null) => ({ group_id, looking_entry });
  const person = (member_id: string, ...games: ReturnType<typeof game>[]) => ({ member_id, name: member_id, name_hi: "", village_unit: "", games, cultural: [], fun: [] });
  const found = groupFromPeople(
    [person("a", game("g", "e1")), person("b", game("g", "e2"), game("h")), person("c", game("g")), person("d", game("h", "e3"))],
    "g",
    "a",
  );
  assert.deepEqual(found.looking.map((l) => [l.entry, l.person]), [["e2", "b"]]);
  assert.deepEqual([...found.inGroup], ["a", "b", "c"]);
});
