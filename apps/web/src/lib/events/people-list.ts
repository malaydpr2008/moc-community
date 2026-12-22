/** Spec 033 (FR-015) and 035: which people the staff list shows. */

export type PeopleFilter = "all" | "over" | "same" | "fee" | "nofee";

export interface PersonLike {
  name: string;
  name_hi: string;
  village_unit: string;
  village_unit_hi: string;
  phone: string;
  invoice_number: string;
  over_limit: boolean;
  total: number;
  waivers: readonly unknown[];
}

export function peopleShown<T extends PersonLike>(
  people: readonly T[],
  filter: PeopleFilter,
  typed: string,
): T[] {
  const words = typed.trim().toLowerCase().split(/\s+/).filter(Boolean);
  return people.filter((p) => {
    if (filter === "over" && !p.over_limit) return false;
    if (filter === "fee" && p.total <= 0) return false;
    if (filter === "nofee" && p.waivers.length === 0) return false;
    const text = [p.name, p.name_hi, p.village_unit, p.village_unit_hi, p.phone, p.invoice_number]
      .join(" ")
      .toLowerCase();
    return words.every((w) => text.includes(w));
  });
}
