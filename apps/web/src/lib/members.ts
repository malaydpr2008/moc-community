/** Spec 010: member card helpers shared by the form and the import preview. Pure. */

const E164 = /^\+[1-9]\d{6,14}$/;

/** The same rules as the server: `98765 43210`, `09876543210`, `919876543210` → `+919876543210`.
 * Returns "" for empty and null for a number that cannot be right. */
export function normalizePhone(raw: string | null | undefined, countryCode = "91"): string | null {
  let text = String(raw ?? "").trim();
  if (text.endsWith(".0")) text = text.slice(0, -2);
  if (!text) return "";
  let plus = text.startsWith("+");
  let digits = text.replace(/\D/g, "");
  if (text.startsWith("00")) {
    plus = true;
    digits = digits.slice(2);
  }
  if (!plus) {
    if (digits.length === 11 && digits.startsWith("0")) digits = countryCode + digits.slice(1);
    else if (digits.length === 10) digits = countryCode + digits;
    else if (!(digits.startsWith(countryCode) && digits.length === countryCode.length + 10)) return null;
  }
  const phone = `+${digits}`;
  return E164.test(phone) && digits.length >= 10 ? phone : null;
}

export const MEMBER_FIELDS = [
  "full_name",
  "father_or_spouse_name",
  "phone",
  "email",
  "gender",
  "date_of_birth",
  "approx_age",
  "village_unit",
  "district",
  "address",
  "work_occupation",
] as const;

export type MemberField = (typeof MEMBER_FIELDS)[number];
export type MemberDraft = Record<MemberField, string>;

export const EMPTY_MEMBER: MemberDraft = {
  full_name: "",
  father_or_spouse_name: "",
  phone: "",
  email: "",
  gender: "",
  date_of_birth: "",
  approx_age: "",
  village_unit: "",
  district: "",
  address: "",
  work_occupation: "",
};

/** The fields that differ from the saved card (for an edit), with empty dates/ages sent as null. */
export function changedFields(before: Partial<Record<MemberField, string | number | null>>, after: MemberDraft) {
  const out: Record<string, string | number | null> = {};
  for (const key of MEMBER_FIELDS) {
    const old = before[key] == null ? "" : String(before[key]);
    const next = after[key].trim();
    if (old !== next) {
      if (key === "date_of_birth") out[key] = next || null;
      else if (key === "approx_age") out[key] = next ? Number(next) : null;
      else out[key] = next;
    }
  }
  return out;
}
