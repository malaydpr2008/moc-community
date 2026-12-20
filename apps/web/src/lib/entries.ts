/** Spec 021: who fits a group, and the list shown in "Enter many". */

export type EntryPerson = {
  id: string;
  full_name: string;
  phone?: string;
  age_group?: string;
  approx_age?: number | null;
  village_unit?: string;
  gender?: string;
  date_of_birth?: string | null;
};

export type EntryDivision = {
  age_min?: number | null;
  age_max?: number | null;
  gender?: string;
};

export type EntryGroup = {
  age_min?: number | null;
  age_max?: number | null;
  gender?: string;
  age_group_filter?: string;
  gender_filter?: string;
  /** Spec 011: the library group; when set, the old filters are not used. */
  division?: EntryDivision | null;
  /** The day ages are counted on (the event's first day); empty = today. */
  age_on?: string | null;
};

const KNOWN_GENDERS = new Set(["MALE", "FEMALE"]);

function localTodayIso(): string {
  const now = new Date();
  return `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, "0")}-${String(now.getDate()).padStart(2, "0")}`;
}

/** Whole years on a day, from a yyyy-mm-dd date of birth. */
export function ageOn(dob: string | null | undefined, day: string | null | undefined): number | null {
  if (!dob) return null;
  const [y, m, d] = dob.slice(0, 10).split("-").map(Number);
  const on = day ? day.slice(0, 10) : localTodayIso();
  const [oy, om, od] = on.split("-").map(Number);
  if (!y || !oy) return null;
  return oy - y - (om < m || (om === m && od < d) ? 1 : 0);
}

function effectiveAge(person: EntryPerson, day: string | null | undefined): number | null {
  const exact = ageOn(person.date_of_birth, day);
  if (exact != null) return exact;
  return person.approx_age ?? null;
}

function oldBand(person: EntryPerson, day: string | null | undefined): string {
  const age = effectiveAge(person, day);
  if (age == null) return person.age_group ?? "";
  if (age < 12) return "UNDER_12";
  if (age < 16) return "UNDER_16";
  if (age < 19) return "UNDER_19";
  if (age >= 45) return "SENIOR_45_PLUS";
  return "OPEN";
}

/**
 * What does not match the group: "age", "gender". As on the server (spec 011): age is counted
 * on the event's first day, and a detail that is not known is allowed (listed in `unknown`).
 */
export function groupFit(
  person: EntryPerson,
  group: EntryGroup,
): { problems: string[]; unknown: string[] } {
  const problems: string[] = [];
  const unknown: string[] = [];
  const genderKnown = KNOWN_GENDERS.has(person.gender ?? "");
  const d = group.division;
  if (d) {
    if (d.age_min != null || d.age_max != null) {
      const age = effectiveAge(person, group.age_on);
      if (age == null) unknown.push("age");
      else if ((d.age_min != null && age < d.age_min) || (d.age_max != null && age > d.age_max))
        problems.push("age");
    }
    if (d.gender) {
      if (!genderKnown) unknown.push("gender");
      else if (person.gender !== d.gender) problems.push("gender");
    }
    return { problems, unknown };
  }
  if (group.age_min != null || group.age_max != null) {
    const age = effectiveAge(person, group.age_on);
    if (age == null) unknown.push("age");
    else if (
      (group.age_min != null && age < group.age_min) ||
      (group.age_max != null && age > group.age_max)
    )
      problems.push("age");
  } else if (group.age_group_filter) {
    const band = oldBand(person, group.age_on);
    if (!band) unknown.push("age");
    else if (band !== group.age_group_filter) problems.push("age");
  }
  const reqGender = group.gender || group.gender_filter || "";
  if (KNOWN_GENDERS.has(reqGender)) {
    if (!genderKnown) unknown.push("gender");
    else if (person.gender !== reqGender) problems.push("gender");
  }
  return { problems, unknown };
}

export function hasRule(group: EntryGroup): boolean {
  const d = group.division;
  if (d) return d.age_min != null || d.age_max != null || Boolean(d.gender);
  return Boolean(
    group.age_min != null ||
      group.age_max != null ||
      KNOWN_GENDERS.has(group.gender ?? "") ||
      group.age_group_filter ||
      KNOWN_GENDERS.has(group.gender_filter ?? ""),
  );
}

/** An empty rule means everyone; a person whose detail is not known still fits. */
export function fitsGroup(person: EntryPerson, group: EntryGroup): boolean {
  return groupFit(person, group).problems.length === 0;
}

/** People not yet in the group, matching the search (name or phone digits), sorted by name. */
export function entryChoices<T extends EntryPerson>(
  people: T[],
  group: EntryGroup,
  entered: Set<string>,
  search: string,
  onlyFits: boolean,
): T[] {
  const words = search.trim().toLowerCase().split(/\s+/).filter(Boolean);
  const digits = search.replace(/\D/g, "");
  return people
    .filter((p) => !entered.has(p.id))
    .filter((p) => !onlyFits || fitsGroup(p, group))
    .filter((p) => {
      if (!words.length) return true;
      const name = p.full_name.toLowerCase();
      if (words.every((w) => name.includes(w))) return true;
      return (
        digits.length >= 3 &&
        (p.phone ?? "").replace(/\D/g, "").includes(digits)
      );
    })
    .sort((a, b) => a.full_name.localeCompare(b.full_name));
}

/** An ISO time as the value of a datetime-local input (the phone's own time zone). */
export function toLocalInput(iso: string | null | undefined): string {
  if (!iso) return "";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return "";
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`;
}
