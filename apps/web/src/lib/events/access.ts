/** Specs 056 and 060: the roles that are given in one panel, in its groups. */

export const RIGHT_GROUPS = [
  { name: "event", rights: ["EVENT_ADMIN"] },
  { name: "small", rights: ["MATCH_STARTER", "STAGE", "JOURNALIST", "TRUSTED_WRITER", "JUDGE"] },
  { name: "site", rights: ["MEMBER_MANAGER", "ADMIN"] },
] as const;
export type RightName = (typeof RIGHT_GROUPS)[number]["rights"][number];

type Held = { right: string; lasting: boolean; games: readonly string[] };

/** The groups with what this person may give; judges only where an event has games with marks. */
export function shownGroups(mayGive: readonly string[], judged: number): { name: "event" | "small" | "site"; rights: RightName[] }[] {
  return RIGHT_GROUPS.map((g) => ({
    name: g.name,
    rights: ([...g.rights] as RightName[]).filter((r) => mayGive.includes(r) && (r !== "JUDGE" || judged > 0)),
  })).filter((g) => g.rights.length > 0);
}

/** Rights that open private details or the whole site: one more question before they are given. */
export function asksFirst(right: RightName, on: boolean): boolean {
  return on && ["MEMBER_MANAGER", "ADMIN"].includes(right);
}

/**
 * Nobody locks themselves out or gives themselves work; the server refuses the same. What a site
 * admin gave for every event is theirs to take away, and a judge of every event is changed among the roles.
 */
export function canSwitch(right: RightName, isMe: boolean, held: Held | undefined, isOwner: boolean): boolean {
  if (isMe) return right === "MEMBER_MANAGER";
  if (!held?.lasting) return true;
  return isOwner && right !== "JUDGE";
}

/** The games a judge has now; a judge of the whole event has them all. */
export function gamesOf(held: Held | undefined, all: readonly string[]): string[] {
  if (!held) return [];
  return held.games.length ? all.filter((id) => held.games.includes(id)) : [...all];
}

/** The same person with the new rights, in both lists. */
export function replaced<P extends { id: string }>(people: readonly P[], person: P): P[] {
  return people.map((p) => (p.id === person.id ? person : p));
}
