import type { FeeBillingBasisEnum, ParticipantSheetRow } from "./sheet-api";

/** Spec 028: what the signed-in member already paid for on one entry. Never about other people. */
export type OwnPaymentMark =
  /** Only this member is on the entry and it is paid: nothing left to pay. */
  | "PAID"
  /** This member's own share is paid, but a partner or teammate is also on the entry. */
  | "OWN_SHARE_PAID"
  | "PENDING"
  | null;

export type OwnPaymentStatuses = Readonly<Record<string, string>>;

export function ownPaymentMark(
  row: Pick<ParticipantSheetRow, "registration_id" | "members">,
  ownStatuses: OwnPaymentStatuses,
): OwnPaymentMark {
  const status = ownStatuses[row.registration_id];
  if (status === "PENDING") return "PENDING";
  if (status !== "VERIFIED") return null;
  return row.members.length > 1 ? "OWN_SHARE_PAID" : "PAID";
}

/**
 * Mirrors the server's compute_expected_receipt_fee: each payable unit counts once, that is
 * (member, activity) for PER_ACTIVITY or (member, activity, entry) for PER_ENTRY. The signed-in
 * member's own share is left out where it is already paid.
 */
export function computeExpectedFeeForRows(
  rows: ParticipantSheetRow[],
  festivalBillingBasis?: FeeBillingBasisEnum,
  ownStatuses: OwnPaymentStatuses = {},
): { expectedTotal: number; unitCount: number } {
  const seenUnits = new Set<string>();
  let total = 0;

  for (const row of rows) {
    const fee = Math.max(0, Math.trunc(row.entry_fee_amount ?? 0));
    if (fee <= 0) continue;

    const basis: FeeBillingBasisEnum =
      row.effective_fee_billing_basis ?? festivalBillingBasis ?? "PER_ACTIVITY";
    const ownPaid = ownStatuses[row.registration_id] === "VERIFIED";
    const subjectKeys =
      row.members && row.members.length > 0
        ? row.members
            .filter((m) => !(ownPaid && m.is_current_user))
            .map((m) => m.member_id ?? `anon:${row.registration_id}:${m.display_name}`)
        : [`anon:${row.registration_id}`];

    for (const subjectKey of subjectKeys) {
      const unitKey =
        basis === "PER_ENTRY"
          ? `${subjectKey}|${row.module_id}|${row.registration_id}`
          : `${subjectKey}|${row.module_id}|*`;
      if (seenUnits.has(unitKey)) continue;
      seenUnits.add(unitKey);
      total += fee;
    }
  }

  return { expectedTotal: total, unitCount: seenUnits.size };
}

/**
 * The people this receipt is for, when the signed-in member is only paying a partner's share.
 * Null means everybody on the chosen entries, which is the server's default.
 */
export function receiptMemberIds(
  rows: ParticipantSheetRow[],
  ownStatuses: OwnPaymentStatuses,
): string[] | null {
  const ids = new Set<string>();
  let ownShareLeftOut = false;
  for (const row of rows) {
    const ownPaid = ownStatuses[row.registration_id] === "VERIFIED";
    for (const m of row.members) {
      if (!m.member_id) return null;
      if (m.is_current_user) {
        if (!ownPaid) return null;
        ownShareLeftOut = true;
      } else {
        ids.add(m.member_id);
      }
    }
  }
  return ownShareLeftOut && ids.size > 0 ? [...ids] : null;
}
