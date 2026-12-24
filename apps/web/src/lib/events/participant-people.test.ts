import assert from "node:assert/strict";
import { test } from "node:test";

import { findPeople, gameNames, peopleFromRows, sortPeople, teamsOf, villagesOf } from "./participant-people.ts";
import type { ParticipantSheetRow } from "./sheet-api";

const member = (n: number, name: string, name_hi: string, village: string, extra = {}) => ({
  member_id: `m${n}`,
  team_member_id: null,
  person_number: `P-000${n}`,
  display_name: name,
  display_name_hi: name_hi,
  village_unit: village,
  village_unit_hi: "",
  is_unclaimed_guest: true,
  is_current_user: false,
  has_my_pending_claim: false,
  ...extra,
});
const row = (id: string, game: string, members: object[], status = "REGISTERED") =>
  ({
    registration_id: id,
    module_id: `mod-${game}`,
    module_slug: game.toLowerCase(),
    category_id: `cat-${id}`,
    activity_name: game,
    activity_name_hi: "",
    status,
    members,
  }) as unknown as ParticipantSheetRow;

const asha = member(1, "Asha Testwala", "आशा टेस्टवाला", "Oakville");
const vik = member(2, "Vikram Demo", "विक्रम डेमो", "Hilltop");
const people = peopleFromRows([
  row("r1", "Chess", [asha]),
  row("r2", "Badminton", [asha, vik]),
  row("r3", "Badminton", [asha]),
  row("r4", "Carrom", [vik], "WITHDRAWN"),
  row("r5", "Carrom", [{ ...member(3, "No Number", "", "Oakville"), person_number: "", member_id: null, team_member_id: "t9" }]),
]);

test("one line for each person, with every game once and no withdrawn entry", () => {
  assert.equal(people.length, 3);
  const a = people.find((p) => p.number === "P-0001")!;
  assert.deepEqual(gameNames(a, "en"), ["Chess", "Badminton"]);
  assert.equal(a.entries.length, 3);
  assert.deepEqual(a.entries[1]?.mates, [{ name: "Vikram Demo", name_hi: "विक्रम डेमो" }]);
  assert.deepEqual(gameNames(people.find((p) => p.number === "P-0002")!, "en"), ["Badminton"]);
});

test("search by name in either language, by village and by number; all words count", () => {
  const names = (text: string) => findPeople(people, { text }).map((p) => p.name);
  assert.deepEqual(names("asha"), ["Asha Testwala"]);
  assert.deepEqual(names("विक्रम"), ["Vikram Demo"]);
  assert.deepEqual(names("oakville no"), ["No Number"]);
  assert.deepEqual(names("p-0002"), ["Vikram Demo"]);
  assert.deepEqual(names("asha hilltop"), []);
});

test("filters by game and village", () => {
  assert.equal(findPeople(people, { moduleId: "mod-Badminton" }).length, 2);
  assert.equal(findPeople(people, { moduleId: "mod-Badminton", village: "oakville" }).length, 1);
  assert.deepEqual(villagesOf(people, "en").map((v) => v.label), ["Hilltop", "Oakville"]);
});

test("sorted by the name the reader sees", () => {
  assert.deepEqual(sortPeople(people, "en").map((p) => p.name), ["Asha Testwala", "No Number", "Vikram Demo"]);
});

test("a team group shows its teams by name, also those without players", () => {
  const team = (id: string, name: string, members: object[], status = "REGISTERED") =>
    ({
      ...row(id, "Relay", members, status),
      category_id: "relay",
      entry_type: "TEAM",
      player_name: name,
      player_name_hi: "",
      is_locked_for_draw: false,
    }) as unknown as ParticipantSheetRow;
  const rows = [
    team("t1", "River 10", [vik, { ...asha, is_current_user: true }]),
    team("t2", "River 2", []),
    team("t3", "Gone", [], "WITHDRAWN"),
    { ...team("t4", "Other group", []), category_id: "else" },
    { ...row("p1", "Relay", [asha]), category_id: "relay", entry_type: "SOLO" } as ParticipantSheetRow,
  ];
  const teams = teamsOf(rows, peopleFromRows(rows), "relay", "en");
  assert.deepEqual(teams.map((x) => x.name), ["River 2", "River 10"]);
  assert.deepEqual(teams.map((x) => x.people.map((p) => p.name)), [[], ["Asha Testwala", "Vikram Demo"]]);
  assert.deepEqual(teams.map((x) => x.isMine), [false, true]);
});
