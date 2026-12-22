import assert from "node:assert/strict";
import { test } from "node:test";

import { addProblem, pushOrder, withWaitingPlayers, type QueuedChange } from "./entry-players.ts";

const add = (id: string, reg: string, name: string, at: string): QueuedChange => ({
  entity_type: "TeamEntryPlayer",
  entity_id: id,
  payload: { registration_id: reg, name },
  created_at: at,
});
const xi = (id: string, match: string, at: string): QueuedChange => ({
  entity_type: "MatchLineup",
  entity_id: id,
  payload: { match_id: match, side: "A", players: [] },
  created_at: at,
});
const balls = (match: string, at: string): QueuedChange => ({
  entity_type: "Match",
  entity_id: match,
  payload: {},
  created_at: at,
  coalesce_key: `balls:${match}`,
});
const ids = (items: QueuedChange[]) => items.map((i) => `${i.entity_type}:${i.entity_id}`);

test("a player added mid-match is sent before the XI, and the XI before the older ball save", () => {
  const waiting = [balls("m1", "10:00"), add("p1", "r1", "Asha", "10:05"), xi("x1", "m1", "10:06")];
  assert.deepEqual(ids(pushOrder(waiting)), ["TeamEntryPlayer:p1", "MatchLineup:x1", "Match:m1"]);
});

test("everything else keeps its order, also other matches and saves that are not balls", () => {
  const hand: QueuedChange = { entity_type: "Match", entity_id: "m1", payload: {}, created_at: "09:00" };
  const waiting = [xi("x1", "m1", "10:06"), balls("m2", "10:01"), hand, balls("m1", "10:07")];
  assert.deepEqual(ids(pushOrder(waiting)), ["Match:m1", "Match:m2", "MatchLineup:x1", "Match:m1"]);
  // The very same moment: the XI still goes first.
  assert.deepEqual(ids(pushOrder([balls("m1", "10:00"), xi("x1", "m1", "10:00")])), ["MatchLineup:x1", "Match:m1"]);
});

test("a pull keeps the players still waiting, once each and only in their own team", () => {
  const server = [{ member_id: "p0", display_name: "Bela" }, { member_id: "p2", display_name: "Chetan" }];
  const waiting = [add("p1", "r1", "Asha", "1"), add("p2", "r1", "Chetan", "2"), add("p3", "r2", "Dev", "3")];
  assert.deepEqual(
    withWaitingPlayers("r1", server, waiting).map((m) => m.member_id),
    ["p0", "p2", "p1"],
  );
  assert.deepEqual(withWaitingPlayers("r9", undefined, waiting), []);
});

test("who can add, until when, and the squad limit", () => {
  const base = { name: "Asha", squadSize: 11, squadMax: 15, hasTeamPage: true, organizer: false, manager: true, groupOpen: true, now: 1000 };
  assert.equal(addProblem(base), null);
  assert.equal(addProblem({ ...base, manager: false }), "forbidden");
  assert.equal(addProblem({ ...base, groupOpen: false }), "entries_closed");
  assert.equal(addProblem({ ...base, closesAt: new Date(1000).toISOString() }), "entries_closed");
  assert.equal(addProblem({ ...base, closesAt: new Date(1001).toISOString() }), null);
  assert.equal(addProblem({ ...base, organizer: true, groupOpen: false }), null);
  assert.equal(addProblem({ ...base, organizer: true, hasTeamPage: false }), "not_team_entry");
  assert.equal(addProblem({ ...base, name: "  " }), "name_needed");
  assert.equal(addProblem({ ...base, squadSize: 15 }), "squad_too_big");
  assert.equal(addProblem({ ...base, squadSize: 40, squadMax: null }), null);
});
