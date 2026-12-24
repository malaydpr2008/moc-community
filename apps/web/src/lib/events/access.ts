/** Specs 056 and 060: the roles that are given in one panel, in its groups. */

export const RIGHT_GROUPS = [
  { name: "event", rights: ["EVENT_ADMIN"] },
  { name: "small", rights: ["MATCH_STARTER", "STAGE", "JOURNALIST", "TRUSTED_WRITER"] },
  { name: "site", rights: ["ADMIN"] },
] as const;
export type RightName = (typeof RIGHT_GROUPS)[number]["rights"][number];

type Held = { right: string; lasting: boolean };

/** The groups with what this person may give. */
export function shownGroups(mayGive: readonly string[]): { name: "event" | "small" | "site"; rights: RightName[] }[] {
  return RIGHT_GROUPS.map((g) => ({
    name: g.name,
    rights: ([...g.rights] as RightName[]).filter((r) => mayGive.includes(r)),
  })).filter((g) => g.rights.length > 0);
}

/** The whole site and private details: one more question before it is given. */
export function asksFirst(right: RightName, on: boolean): boolean {
  return on && right === "ADMIN";
}

/**
 * Nobody locks themselves out or gives themselves work; the server refuses the same. What a site
 * admin gave for every event is theirs to take away.
 */
export function canSwitch(isMe: boolean, held: Held | undefined, isOwner: boolean): boolean {
  return !isMe && (isOwner || !held?.lasting);
}

/** The same person with the new rights, in both lists. */
export function replaced<P extends { id: string }>(people: readonly P[], person: P): P[] {
  return people.map((p) => (p.id === person.id ? person : p));
}
