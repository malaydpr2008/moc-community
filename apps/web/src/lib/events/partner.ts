/** Who can be the partner of somebody who looks for one in a doubles group. */
export interface PartnerPerson {
  id: string;
  full_name: string;
  full_name_hi?: string;
  village_unit?: string | null;
}

const tidy = (text: string) => text.trim().replace(/\s+/g, " ");
const low = (text: string | null | undefined) => tidy(text ?? "").toLowerCase();

/** People of the site for the typed words: who can be chosen, and who is in the group already. */
export function partnerFound<T extends PartnerPerson>(people: readonly T[], typed: string, inGroup: ReadonlySet<string>, most = 8): { free: T[]; here: T[] } {
  const words = low(typed).split(" ").filter(Boolean);
  if (words.length === 0) return { free: [], here: [] };
  const all = people
    .filter((p) => {
      const text = [p.full_name, p.full_name_hi, p.village_unit].map(low).join(" ");
      return words.every((w) => text.includes(w));
    })
    .sort((a, b) => Number(low(b.full_name).startsWith(words[0])) - Number(low(a.full_name).startsWith(words[0])) || a.full_name.localeCompare(b.full_name));
  return { free: all.filter((p) => !inGroup.has(p.id)).slice(0, most), here: all.filter((p) => inGroup.has(p.id)).slice(0, 3) };
}

/** The typed text as the name of a new person; empty while it is too short to be one. */
export function newPartnerName(typed: string): string {
  const name = tidy(typed);
  return name.length >= 2 ? name : "";
}

interface GameLike {
  group_id: string;
  looking_entry: string | null;
}
export interface PersonWithGames {
  member_id: string;
  name: string;
  name_hi: string;
  village_unit: string;
  games: readonly GameLike[];
  cultural: readonly GameLike[];
  fun: readonly GameLike[];
}

export const allGames = <G,>(p: { games: readonly G[]; cultural: readonly G[]; fun: readonly G[] }): G[] => [...p.games, ...p.cultural, ...p.fun];

/** From the list of all people of an event: who else looks in this group, and who is in it. */
export function groupFromPeople(people: readonly PersonWithGames[], groupId: string, self: string) {
  const inGroup = new Set<string>();
  const looking: { entry: string; name: string; name_hi: string; village_unit: string }[] = [];
  for (const p of people) {
    const here = allGames(p).filter((g) => g.group_id === groupId);
    if (here.length === 0) continue;
    inGroup.add(p.member_id);
    const entry = here.find((g) => g.looking_entry)?.looking_entry;
    if (entry && p.member_id !== self) looking.push({ entry, name: p.name, name_hi: p.name_hi, village_unit: p.village_unit });
  }
  return { inGroup, looking };
}
