import assert from "node:assert/strict";
import test from "node:test";

import { computeExpectedFeeForRows, ownPaymentMark, receiptMemberIds } from "./receipt-rows.ts";
import type { ParticipantSheetRow } from "./sheet-api.ts";

function member(id: string | null, mine = false) {
  return { member_id: id, display_name: id ?? "Guest", is_current_user: mine };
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
  assert.deepEqual(receiptMemberIds([pair], { r2: "VERIFIED" }), ["partner"]);
  assert.equal(receiptMemberIds([pair], {}), null);
  // The member still owes for the single, so the receipt is for everybody.
  assert.equal(receiptMemberIds([pair, single], { r2: "VERIFIED" }), null);
  // A guest without a profile cannot be named, so nobody is left out by mistake.
  const withGuest = row("r5", "game-c", [member("me", true), member(null)]);
  assert.equal(receiptMemberIds([withGuest], { r5: "VERIFIED" }), null);
});
