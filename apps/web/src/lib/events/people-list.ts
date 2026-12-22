/** Spec 033 (FR-015) and 035: which people the staff list shows. */

/** Spec 037 (FR-012): "several" to "nophone" are for planning the schedule and filling gaps. */
export type PeopleFilter =
  | "all"
  | "over"
  | "same"
  | "several"
  | "sharing"
  | "nodob"
  | "nophone"
  | "fee"
  | "nofee";

export interface PersonLike {
  name: string;
  name_hi: string;
  village_unit: string;
  village_unit_hi: string;
  phone: string;
  invoice_number: string;
  person_number: string;
  has_birth_date: boolean;
  games: readonly { name: string }[];
  cultural: readonly { name: string }[];
  fun: readonly { name: string }[];
  over_limit: boolean;
  total: number;
  waivers: readonly unknown[];
}

/** Different games: singles and doubles of one game are one, as on the server. */
export const gamesOf = (p: Pick<PersonLike, "games" | "cultural" | "fun">): number =>
  new Set([...p.games, ...p.cultural, ...p.fun].map((g) => g.name)).size;

export function peopleShown<T extends PersonLike>(
  people: readonly T[],
  filter: PeopleFilter,
  typed: string,
): T[] {
  // Missing details are asked for village by village.
  const byVillage = filter === "nodob" || filter === "nophone";
  const words = typed.trim().toLowerCase().split(/\s+/).filter(Boolean);
  const found = people.filter((p) => {
    if (filter === "over" && !p.over_limit) return false;
    if (filter === "fee" && p.total <= 0) return false;
    if (filter === "nofee" && p.waivers.length === 0) return false;
    if (filter === "several" && gamesOf(p) < 2) return false;
    if (filter === "nodob" && p.has_birth_date) return false;
    if (filter === "nophone" && p.phone) return false;
    const text = [p.name, p.name_hi, p.village_unit, p.village_unit_hi, p.phone, p.invoice_number, p.person_number]
      .join(" ")
      .toLowerCase();
    return words.every((w) => text.includes(w));
  });
  return byVillage
    ? found.sort((a, b) => a.village_unit.localeCompare(b.village_unit) || a.name.localeCompare(b.name))
    : found;
}
