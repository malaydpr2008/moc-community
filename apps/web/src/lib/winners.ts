/** Spec 011 Part C: the Winners page address for a set of filters. */

export type WinnersFilter = { year: number | null; activity: string; group: string };

export function winnersHref(filter: WinnersFilter): string {
  const q = new URLSearchParams();
  if (filter.year) q.set("year", String(filter.year));
  if (filter.activity) q.set("activity", filter.activity);
  if (filter.group) q.set("group", filter.group);
  const s = q.toString();
  return s ? `/winners?${s}` : "/winners";
}

/** Gold, silver, bronze counts for a list of places. */
export function medalCounts(ranks: number[]): { gold: number; silver: number; bronze: number } {
  return {
    gold: ranks.filter((r) => r === 1).length,
    silver: ranks.filter((r) => r === 2).length,
    bronze: ranks.filter((r) => r === 3).length,
  };
}
