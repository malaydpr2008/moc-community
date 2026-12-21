import type {
  ParticipantSheetRow,
  ParticipantSheetStaffFields,
  PatchedAdminDirectEdit,
} from "./sheet-api";

/**
 * Spec 028 FR-002: the staff edit form sends only what was changed in it. Anything else may have
 * changed on the server since the form was opened, a payment approval for example.
 */
export type DirectEditValues = Pick<
  PatchedAdminDirectEdit,
  | "full_name"
  | "full_name_hi"
  | "village_unit"
  | "village_unit_hi"
  | "phone"
  | "date_of_birth"
  | "approx_age"
  | "gender"
  | "father_or_spouse_name"
  | "district"
  | "email"
  | "payment_status"
  | "payment_note"
  | "team_name"
  | "team_name_hi"
  | "category_id"
  | "status"
  | "seed_number"
  | "needs_partner"
  | "requested_partner_name"
  | "notes"
>;

/** English fields whose Hindi twin goes with them, so an old Hindi name never stays behind. */
const HINDI_TWIN = {
  full_name: "full_name_hi",
  village_unit: "village_unit_hi",
  team_name: "team_name_hi",
} as const;

export function changedValues(
  opened: DirectEditValues,
  current: DirectEditValues,
): Partial<PatchedAdminDirectEdit> {
  const out: Record<string, unknown> = {};
  for (const [key, value] of Object.entries(current)) {
    if (value !== opened[key as keyof DirectEditValues]) out[key] = value;
  }
  for (const [en, hi] of Object.entries(HINDI_TWIN)) {
    if (en in out && hi in current) out[hi] = current[hi as keyof DirectEditValues];
  }
  // A known date of birth wins over approximate age, so never save a non-null approx_age beside it.
  if (current.date_of_birth?.trim() && out.approx_age != null) {
    delete out.approx_age;
  }
  // Tells the server which status staff were looking at, so a newer one is never replaced.
  if (("payment_status" in out || "payment_note" in out) && opened.payment_status) {
    out.payment_status_seen = opened.payment_status;
  }
  return out as Partial<PatchedAdminDirectEdit>;
}

/**
 * The participant sheet exposes a single calculated `age` value. When a date of birth is present,
 * leave the approximate-age input blank so that calculated age is never saved back as `approx_age`.
 */
export function initialApproxAge(
  staff: Pick<ParticipantSheetStaffFields, "age" | "date_of_birth"> | null | undefined,
): string {
  if (staff?.date_of_birth?.trim()) return "";
  return staff?.age != null ? String(staff.age) : "";
}

/** The person being edited: by profile, or by place in the team when only a name is known. */
export function editTarget(
  person: ParticipantSheetRow["members"][number] | undefined,
): Partial<PatchedAdminDirectEdit> {
  if (person?.member_id) return { target_member_id: person.member_id };
  if (person?.team_member_id) return { target_team_member_id: person.team_member_id };
  return {};
}
