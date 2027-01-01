/** Who can be the partner of somebody who looks for one in a doubles group. */
export interface PartnerPerson {
  id: string;
  full_name: string;
  full_name_hi?: string;
  village_unit?: string | null;
}

const tidy = (text: string) => text.trim().replace(/\s+/g, " ");
const low = (text: string | null | undefined) => tidy(text ?? "").toLowerCase();

/**
 * Whoever has all the typed words. When nobody has, whoever has the first one: a visitor may have
 * written the family name in another way.
 */
export function byWords<T>(list: readonly T[], typed: string, textOf: (one: T) => string): T[] {
  const words = low(typed).split(" ").filter(Boolean);
  const all = list.filter((one) => words.every((w) => low(textOf(one)).includes(w)));
  if (all.length > 0 || words.length < 2 || words[0].length < 3) return all;
  return list.filter((one) => low(textOf(one)).split(" ").includes(words[0]));
}

/** People of the site for the typed words: who can be chosen, and who is in the group already. */
export function partnerFound<T extends PartnerPerson>(people: readonly T[], typed: string, inGroup: ReadonlySet<string>, most = 8): { free: T[]; here: T[] } {
  const words = low(typed).split(" ").filter(Boolean);
  if (words.length === 0) return { free: [], here: [] };
  const all = byWords(people, typed, (p) => [p.full_name, p.full_name_hi, p.village_unit].filter(Boolean).join(" "))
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
  const looking: { entry: string; person: string; name: string; name_hi: string; village_unit: string }[] = [];
  for (const p of people) {
    const here = allGames(p).filter((g) => g.group_id === groupId);
    if (here.length === 0) continue;
    inGroup.add(p.member_id);
    const entry = here.find((g) => g.looking_entry)?.looking_entry;
    if (entry && p.member_id !== self) looking.push({ entry, person: p.member_id, name: p.name, name_hi: p.name_hi, village_unit: p.village_unit });
  }
  return { inGroup, looking };
}

/** One line of the list of participants, as far as this file needs it. */
export interface PartnerRow {
  registration_id: string;
  entry_type: string;
  category_id: string;
  needs_partner: boolean;
  is_locked_for_draw: boolean;
  status: string;
  members: readonly unknown[];
}

/** Who else looks for a partner in the group of this entry. */
export function othersWhoLook<R extends PartnerRow>(rows: readonly R[], row: PartnerRow | null | undefined): R[] {
  if (!row || row.entry_type !== "DOUBLES") return [];
  return rows.filter(
    (other) =>
      other.registration_id !== row.registration_id &&
      other.entry_type === "DOUBLES" &&
      other.category_id === row.category_id &&
      other.needs_partner &&
      !other.is_locked_for_draw &&
      (other.status === "REGISTERED" || other.status === "CHECKED_IN") &&
      other.members.length === 1,
  );
}

const PARTNER_KEYS: readonly string[] = ["partner_name", "needs_partner"];

/** A request that names a partner by a typed name, for a player who still looks: a pair answers it. */
export function partnerAsked(request: {
  status: string;
  is_locked_for_draw: boolean;
  registration_id: string | null;
  proposed_changes: Record<string, unknown>;
  current_live_values: Record<string, unknown>;
}): { entry: string; wish: string; only: boolean } | null {
  const asked = request.proposed_changes;
  const wish = tidy(String(asked.partner_name ?? ""));
  if (request.status !== "PENDING" || request.is_locked_for_draw || !request.registration_id || !wish) return null;
  if (request.current_live_values.needs_partner !== true) return null;
  if (asked.withdraw || asked.category_id || asked.partner_registration_id) return null;
  return { entry: request.registration_id, wish, only: Object.keys(asked).every((key) => PARTNER_KEYS.includes(key)) };
}

export interface LookingPlayer {
  entry: string;
  person?: string | null;
  name: string;
  otherName?: string;
  village?: string;
}
export type QuickPartner =
  | { kind: "looking"; id: string; name: string; village: string }
  | { kind: "person"; id: string; name: string; village: string }
  | { kind: "new"; id: "new"; name: string; village: "" };

/**
 * Whom the typed words can mean, for typing many partners one after the other. `sure` is the one that
 * Enter takes: only when the words fit one single person, else -1 and somebody has to choose. Without the list
 * of the site (`listed` false) a new name is never sure, because the person may be there already.
 */
export function quickPartners(
  looking: readonly LookingPlayer[],
  people: readonly PartnerPerson[],
  typed: string,
  inGroup: ReadonlySet<string>,
  listed: boolean,
  /** The player whose partner is typed. */
  self?: string | null,
): { options: QuickPartner[]; here: string[]; sure: number } {
  const words = low(typed).split(" ").filter(Boolean);
  const textOf = (l: LookingPlayer) => [l.name, l.otherName, l.village].filter(Boolean).join(" ");
  const look = byWords(looking, typed, textOf);
  const fresh = newPartnerName(typed);
  const found = fresh ? partnerFound(people.filter((p) => p.id !== self), typed, inGroup) : { free: [], here: [] };
  // Whoever looks here is offered with their own entry already.
  const here = found.here.filter((p) => p.id !== self && !look.some((l) => l.person === p.id)).map((p) => p.full_name);
  const options: QuickPartner[] = [
    ...look.map((l) => ({ kind: "looking" as const, id: l.entry, name: l.name, village: l.village ?? "" })),
    ...found.free.map((p) => ({ kind: "person" as const, id: p.id, name: p.full_name, village: p.village_unit ?? "" })),
    ...(fresh ? [{ kind: "new" as const, id: "new" as const, name: fresh, village: "" as const }] : []),
  ];
  const known = look.length + found.free.length;
  let sure = -1;
  if (fresh && listed && here.length === 0) {
    if (known === 0) sure = 0;
    else if (known === 1) {
      const text = look.length ? textOf(look[0]) : [found.free[0].full_name, found.free[0].full_name_hi, found.free[0].village_unit].filter(Boolean).join(" ");
      if (words.every((w) => low(text).includes(w))) sure = 0;
    }
  }
  return { options, here, sure };
}
