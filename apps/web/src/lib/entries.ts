/** Spec 021: who fits a group, and the list shown in "Enter many". */

export type EntryPerson = {
  id: string;
  full_name: string;
  phone?: string;
  age_group?: string;
  gender?: string;
};

export type EntryGroup = { age_group_filter?: string; gender_filter?: string };

/** An empty filter means everyone; a person without the detail does not fit a set filter. */
export function fitsGroup(person: EntryPerson, group: EntryGroup): boolean {
  const age = group.age_group_filter ?? "";
  const gender = group.gender_filter ?? "";
  if (age && person.age_group !== age) return false;
  if (gender && person.gender !== gender) return false;
  return true;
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
