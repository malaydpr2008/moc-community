import assert from "node:assert/strict";
import test from "node:test";

import { applyLocalKnockoutAdvance, type KnockoutMatchLike } from "./knockout-local.ts";

const baseNext: KnockoutMatchLike = {
  id: "m-sf",
  status: "SCHEDULED",
  side_a_registration_id: null,
  side_b_registration_id: "reg-3",
  side_a_name: "TBD",
  side_b_name: "Player Three",
  side_a_seed: null,
  side_b_seed: 3,
};

test("advances Side A winner into slot A locally", () => {
  const decided: KnockoutMatchLike = {
    id: "m-qf1",
    status: "COMPLETED",
    winner_side: "A",
    side_a_registration_id: "reg-1",
    side_b_registration_id: "reg-2",
    side_a_name: "Player One",
    side_b_name: "Player Two",
    side_a_seed: 1,
    side_b_seed: 4,
    next_match_id: "m-sf",
    next_match_slot: "A",
  };
  const updated = applyLocalKnockoutAdvance(decided, baseNext);
  assert.ok(updated);
  assert.equal(updated.side_a_registration_id, "reg-1");
  assert.equal(updated.side_a_name, "Player One");
  assert.equal(updated.side_a_seed, 1);
  assert.equal(updated.side_b_name, "Player Three");
});

test("advances Walkover winner into slot B locally", () => {
  const decided: KnockoutMatchLike = {
    id: "m-qf2",
    status: "WALKOVER",
    winner_side: "B",
    side_a_registration_id: "reg-4",
    side_b_registration_id: "reg-5",
    side_a_name: "Player Four",
    side_b_name: "Player Five",
    side_a_seed: 2,
    side_b_seed: 6,
    next_match_id: "m-sf",
    next_match_slot: "B",
  };
  const updated = applyLocalKnockoutAdvance(decided, baseNext);
  assert.ok(updated);
  assert.equal(updated.side_b_registration_id, "reg-5");
  assert.equal(updated.side_b_name, "Player Five");
  assert.equal(updated.side_b_seed, 6);
});

test("clears next match slot back to TBD when cleared while next match is scheduled", () => {
  const cleared: KnockoutMatchLike = {
    id: "m-qf1",
    status: "SCHEDULED",
    winner_side: "",
    side_a_registration_id: "reg-1",
    side_b_registration_id: "reg-2",
    side_a_name: "Player One",
    side_b_name: "Player Two",
    next_match_id: "m-sf",
    next_match_slot: "A",
  };
  const filledNext: KnockoutMatchLike = {
    ...baseNext,
    side_a_registration_id: "reg-1",
    side_a_name: "Player One",
    side_a_seed: 1,
  };
  const updated = applyLocalKnockoutAdvance(cleared, filledNext);
  assert.ok(updated);
  assert.equal(updated.side_a_registration_id, null);
  assert.equal(updated.side_a_name, "TBD");
  assert.equal(updated.side_a_seed, null);
});

test("does not clear next match slot when next match is already completed", () => {
  const cleared: KnockoutMatchLike = {
    id: "m-qf1",
    status: "SCHEDULED",
    winner_side: "",
    side_a_name: "Player One",
    side_b_name: "Player Two",
    next_match_id: "m-sf",
    next_match_slot: "A",
  };
  const decidedNext: KnockoutMatchLike = { ...baseNext, status: "COMPLETED" };
  assert.equal(applyLocalKnockoutAdvance(cleared, decidedNext), null);
});
