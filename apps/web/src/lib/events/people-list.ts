/** Spec 033 (FR-015): which people the staff list shows. */

/** Spec 037 (FR-012): "several" to "nophone" are for planning the schedule and filling gaps. */
export type PeopleFilter =
  | "all"
  | "partner"
  | "over"
  | "same"
  | "several"
  | "sharing"
  | "nodob"
  | "nophone";

interface GameLike {
  name: string;
  /** The entry of a doubles group that still needs a partner. */
  looking_entry?: string | null;
}

export interface PersonLike {
  name: string;
  name_hi: string;
  village_unit: string;
  village_unit_hi: string;
  phone: string;
  person_number: string;
  has_birth_date: boolean;
  games: readonly GameLike[];
  cultural: readonly GameLike[];
  fun: readonly GameLike[];
  over_limit: boolean;
}

export const isLooking = (p: Pick<PersonLike, "games" | "cultural" | "fun">): boolean =>
  [...p.games, ...p.cultural, ...p.fun].some((g) => Boolean(g.looking_entry));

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
    if (filter === "partner" && !isLooking(p)) return false;
    if (filter === "over" && !p.over_limit) return false;
    if (filter === "several" && gamesOf(p) < 2) return false;
    if (filter === "nodob" && p.has_birth_date) return false;
    if (filter === "nophone" && p.phone) return false;
    const text = [p.name, p.name_hi, p.village_unit, p.village_unit_hi, p.phone, p.person_number]
      .join(" ")
      .toLowerCase();
    return words.every((w) => text.includes(w));
  });
  return byVillage
    ? found.sort((a, b) => a.village_unit.localeCompare(b.village_unit) || a.name.localeCompare(b.name))
    : found;
}
