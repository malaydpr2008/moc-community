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

/** By entry id: people on that entry whose share this receipt does not pay. */
export type LeftOutPeople = Readonly<Record<string, readonly string[]>>;

type SheetPerson = ParticipantSheetRow["members"][number];

/** The person's profile, or their place in the pair or team when only a name is known. */
export function personId(person: SheetPerson): string | null {
  return person.member_id ?? person.team_member_id ?? null;
}

/** People on the entry who still have a share to pay: all but the member who already paid. */
export function payablePeople(
  row: ParticipantSheetRow,
  ownStatuses: OwnPaymentStatuses,
): SheetPerson[] {
  const ownPaid = ownStatuses[row.registration_id] === "VERIFIED";
  return row.members.filter((m) => !(ownPaid && m.is_current_user));
}

function coveredPeople(
  row: ParticipantSheetRow,
  ownStatuses: OwnPaymentStatuses,
  leftOut: LeftOutPeople,
): SheetPerson[] {
  const out = leftOut[row.registration_id] ?? [];
  return payablePeople(row, ownStatuses).filter((m) => {
    const id = personId(m);
    return id === null || !out.includes(id);
  });
}

/**
 * Mirrors the server's compute_expected_receipt_fee: each payable unit counts once, that is
 * (member, activity) for PER_ACTIVITY, (member, activity, entry) for PER_ENTRY, and one unit per
 * team entry for PER_TEAM (spec 031: the team pays once, whoever is ticked). The signed-in
 * member's own share is left out where it is already paid, and so is everybody in `leftOut`.
 */
export function computeExpectedFeeForRows(
  rows: ParticipantSheetRow[],
  festivalBillingBasis?: FeeBillingBasisEnum,
  ownStatuses: OwnPaymentStatuses = {},
  leftOut: LeftOutPeople = {},
): { expectedTotal: number; unitCount: number } {
  const seenUnits = new Set<string>();
  let total = 0;

  for (const row of rows) {
    const fee = Math.max(0, Math.trunc(row.entry_fee_amount ?? 0));
    if (fee <= 0) continue;

    const basis: FeeBillingBasisEnum =
      row.effective_fee_billing_basis ?? festivalBillingBasis ?? "PER_ACTIVITY";
    const teamFee = basis === "PER_TEAM" && (row.members?.length ?? 0) > 1;
    const subjectKeys = teamFee
      ? ownStatuses[row.registration_id] !== "VERIFIED" &&
        row.members!.some((m) => {
          const id = personId(m);
          return id === null || !(leftOut[row.registration_id] ?? []).includes(id);
        })
        ? [`team:${row.registration_id}`]
        : []
      : row.members && row.members.length > 0
        ? coveredPeople(row, ownStatuses, leftOut).map(
            (m) => personId(m) ?? `anon:${row.registration_id}:${m.display_name}`,
          )
        : [`anon:${row.registration_id}`];

    for (const subjectKey of subjectKeys) {
      const unitKey =
        basis === "PER_ENTRY" || basis === "PER_TEAM"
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
 * Who this receipt pays for, entry by entry. Null means everybody on the chosen entries, which is
 * also what the server assumes for an entry that is not listed.
 */
export function receiptEntryPeople(
  rows: ParticipantSheetRow[],
  ownStatuses: OwnPaymentStatuses,
  leftOut: LeftOutPeople,
): Record<string, string[]> | null {
  const chosen: Record<string, string[]> = {};
  for (const row of rows) {
    const covered = coveredPeople(row, ownStatuses, leftOut);
    if (covered.length === 0 || covered.length === row.members.length) continue;
    chosen[row.registration_id] = covered
      .map(personId)
      .filter((id): id is string => id !== null);
  }
  return Object.keys(chosen).length > 0 ? chosen : null;
}
