/** Spec 033 (FR-015): which people the staff list shows. */

export type PeopleFilter = "all" | "over" | "same" | "due";

export interface PersonLike {
  name: string;
  name_hi: string;
  village_unit: string;
  village_unit_hi: string;
  phone: string;
  invoice_number: string;
  over_limit: boolean;
  balance_due: number;
}

export function peopleShown<T extends PersonLike>(
  people: readonly T[],
  filter: PeopleFilter,
  typed: string,
): T[] {
  const words = typed.trim().toLowerCase().split(/\s+/).filter(Boolean);
  return people.filter((p) => {
    if (filter === "over" && !p.over_limit) return false;
    if (filter === "due" && p.balance_due <= 0) return false;
    const text = [p.name, p.name_hi, p.village_unit, p.village_unit_hi, p.phone, p.invoice_number]
      .join(" ")
      .toLowerCase();
    return words.every((w) => text.includes(w));
  });
}
