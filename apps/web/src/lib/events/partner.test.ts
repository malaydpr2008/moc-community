import assert from "node:assert/strict";
import { test } from "node:test";

import { byWords, groupFromPeople, newPartnerName, othersWhoLook, partnerAsked, partnerFound, quickPartners } from "./partner.ts";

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

test("Enter takes a partner only when the typed words fit one single person", () => {
  const looking = [{ entry: "e4", name: "Dev Trial", village: "North" }, { entry: "e5", name: "Esha Trial", village: "East" }];
  const ask = (typed: string, listed = true, inGroup = new Set<string>()) => quickPartners(looking, people, typed, inGroup, listed);
  const sure = (typed: string, listed = true) => {
    const { options, sure: at } = ask(typed, listed);
    return at < 0 ? null : [options[at].kind, options[at].id];
  };
  assert.deepEqual(sure("dev"), ["looking", "e4"]);
  assert.deepEqual(sure("bela"), ["person", "3"]);
  assert.equal(sure("trial"), null);
  assert.equal(sure("asha"), null);
  // Written in another way: shown, and somebody has to choose.
  assert.equal(sure("Bela Exampel"), null);
  assert.deepEqual(ask("Bela Exampel").options.map((o) => o.kind), ["person", "new"]);
  assert.deepEqual(sure("Chetan Other"), ["new", "new"]);
  // The list of the site did not come: the person may be there already.
  assert.equal(sure("Chetan Other", false), null);
  // Nothing typed: everybody who looks is offered, and Enter does nothing.
  assert.deepEqual(ask("").options.map((o) => o.id), ["e4", "e5"]);
  assert.equal(sure(""), null);
  // Somebody of that name is in the group already.
  const taken = ask("bela", true, new Set(["3"]));
  assert.deepEqual([taken.here, taken.sure], [["Bela Example"], -1]);
  // But not the player whose partner is typed, nor one who looks and is offered already.
  const self = quickPartners([{ entry: "e2", person: "2", name: "Example Asha" }], people, "asha", new Set(["1", "2"]), true, "1");
  assert.deepEqual([self.here, self.options.map((o) => o.id), self.sure], [[], ["e2", "new"], 0]);
});
