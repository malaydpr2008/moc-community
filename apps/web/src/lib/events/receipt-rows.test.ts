import assert from "node:assert/strict";
import test from "node:test";

import { computeExpectedFeeForRows, ownPaymentMark, receiptEntryPeople } from "./receipt-rows.ts";
import type { ParticipantSheetRow } from "./sheet-api.ts";

function member(id: string | null, mine = false, place: string | null = null) {
  return { member_id: id, team_member_id: place, display_name: id ?? "Guest", is_current_user: mine };
}

function row(id: string, moduleId: string, members: ReturnType<typeof member>[], fee = 100) {
  return {
    registration_id: id,
    module_id: moduleId,
    entry_fee_amount: fee,
    effective_fee_billing_basis: "PER_ACTIVITY",
    members,
  } as unknown as ParticipantSheetRow;
}

const single = row("r1", "game-a", [member("me", true)]);
const pair = row("r2", "game-b", [member("me", true), member("partner")]);

test("a member's own paid entry is marked, a shared one can still be paid for the partner", () => {
  const paid = { r1: "VERIFIED", r2: "VERIFIED" };
  assert.equal(ownPaymentMark(single, paid), "PAID");
  assert.equal(ownPaymentMark(pair, paid), "OWN_SHARE_PAID");
  assert.equal(ownPaymentMark(single, { r1: "PENDING" }), "PENDING");
  assert.equal(ownPaymentMark(single, { r1: "REJECTED" }), null);
  assert.equal(ownPaymentMark(single, {}), null);
});

test("the expected total leaves out the share the member already paid", () => {
  assert.deepEqual(computeExpectedFeeForRows([single, pair]), { expectedTotal: 300, unitCount: 3 });
  assert.deepEqual(computeExpectedFeeForRows([pair], "PER_ACTIVITY", { r2: "VERIFIED" }), {
    expectedTotal: 100,
    unitCount: 1,
  });
});

test("one activity counts once per person, or once per entry when set so", () => {
  const second = row("r3", "game-a", [member("me", true)]);
  assert.equal(computeExpectedFeeForRows([single, second]).expectedTotal, 100);
  const perEntry = [single, second].map((r) => ({
    ...r,
    effective_fee_billing_basis: "PER_ENTRY" as const,
  }));
  assert.equal(computeExpectedFeeForRows(perEntry).expectedTotal, 200);
  assert.equal(computeExpectedFeeForRows([row("r4", "free", [member("me")], 0)]).unitCount, 0);
});

test("a receipt names only the partner when the member's own share is paid", () => {
  assert.deepEqual(receiptEntryPeople([pair], { r2: "VERIFIED" }, {}), { r2: ["partner"] });
  assert.equal(receiptEntryPeople([pair], {}, {}), null);
  // The choice is per entry: the member still pays for the single.
  assert.deepEqual(receiptEntryPeople([pair, single], { r2: "VERIFIED" }, {}), {
    r2: ["partner"],
  });
});

test("the total and the receipt follow who is ticked in a pair or team", () => {
  const leftOut = { r2: ["partner"] };
  assert.deepEqual(receiptEntryPeople([pair], {}, leftOut), { r2: ["me"] });
  assert.deepEqual(computeExpectedFeeForRows([pair], "PER_ACTIVITY", {}, leftOut), {
    expectedTotal: 100,
    unitCount: 1,
  });
});

test("a partner known only by name can be chosen or left out", () => {
  const named = row("r5", "game-c", [member("me", true), member(null, false, "place-2")]);
  assert.equal(computeExpectedFeeForRows([named]).expectedTotal, 200);
  assert.deepEqual(receiptEntryPeople([named], { r5: "VERIFIED" }, {}), { r5: ["place-2"] });
  assert.deepEqual(receiptEntryPeople([named], {}, { r5: ["place-2"] }), { r5: ["me"] });
});

test("spec 031: a team with one fee counts once, and not at all once the team has paid", () => {
  const team = {
    ...row("r6", "game-d", [member("me", true), member("p2"), member("p3"), member(null, false, "p4")]),
    effective_fee_billing_basis: "PER_TEAM" as const,
  };
  assert.deepEqual(computeExpectedFeeForRows([team]), { expectedTotal: 100, unitCount: 1 });
  assert.deepEqual(computeExpectedFeeForRows([team], "PER_ACTIVITY", { r6: "VERIFIED" }), {
    expectedTotal: 0,
    unitCount: 0,
  });
});
