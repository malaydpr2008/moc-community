/** Spec 070: correct the people of an entry where it stands. Pure, tested in plain Node. */
import type { EntryPersonForm, PatchedAdminDirectEdit } from "@moc-community/api-client";

/** The person as typed: a phone sends text. */
export interface TypedPerson {
  full_name: string;
  full_name_hi: string;
  village_unit: string;
  village_unit_hi: string;
  phone: string;
  approx_age: string;
  gender: string;
}
export const PERSON_FIELDS = ["full_name", "full_name_hi", "village_unit", "village_unit_hi", "phone", "approx_age", "gender"] as const;

export const typedFrom = (p: EntryPersonForm): TypedPerson => ({
  full_name: p.full_name,
  full_name_hi: p.full_name_hi,
  village_unit: p.village_unit,
  village_unit_hi: p.village_unit_hi,
  phone: p.phone,
  approx_age: p.approx_age === null ? "" : String(p.approx_age),
  gender: p.gender,
});

const clean = (key: keyof TypedPerson, text: string) => {
  const value = text.trim().replace(/\s+/g, " ");
  return key === "approx_age" ? (value ? Number(value) : null) : value;
};

export function personProblem(typed: TypedPerson): "name" | "age" | null {
  if (!typed.full_name.trim()) return "name";
  const age = typed.approx_age.trim();
  return age && !(/^\d{1,3}$/.test(age) && Number(age) >= 1 && Number(age) <= 120) ? "age" : null;
}

/** Only what was changed, with what stood there before, so that the server can see a change by somebody else. */
export function personChange(person: EntryPersonForm, typed: TypedPerson): PatchedAdminDirectEdit | null {
  const before = typedFrom(person);
  const change: Record<string, unknown> = {};
  const shown: Record<string, unknown> = {};
  for (const key of PERSON_FIELDS) {
    const value = clean(key, typed[key]);
    if (value === clean(key, before[key])) continue;
    change[key] = value;
    shown[key] = person[key];
  }
  if (!Object.keys(change).length) return null;
  const who = person.member_id ? { target_member_id: person.member_id } : { target_team_member_id: person.team_member_id };
  return { ...change, ...who, shown } as PatchedAdminDirectEdit;
}
