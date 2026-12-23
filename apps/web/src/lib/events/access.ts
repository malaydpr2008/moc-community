/** Spec 056: the rights a site admin gives, in the groups of the panel. */

export const RIGHT_GROUPS = [
  { name: "small", rights: ["JOURNALIST", "TRUSTED_WRITER", "MATCH_STARTER", "STAGE"] },
  { name: "event", rights: ["EVENT_ADMIN", "ORGANIZER"] },
  { name: "site", rights: ["MEMBER_MANAGER", "ADMIN"] },
] as const;
export type RightName = (typeof RIGHT_GROUPS)[number]["rights"][number];

/** Event admins start matches too, so this small right is only shown to take it from who has it. */
export function shownRights<R extends string>(rights: readonly R[], has: (right: R) => boolean): R[] {
  return rights.filter((r) => r !== "MATCH_STARTER" || has(r));
}

/** Rights that open private details or the whole event: one more question before they are given. */
export function asksFirst(right: RightName, on: boolean): boolean {
  return on && ["ORGANIZER", "MEMBER_MANAGER", "ADMIN"].includes(right);
}

/** Their own switches for tasks need no switch, and nobody locks themselves out. */
export function canSwitch(right: RightName, isMe: boolean): boolean {
  return !isMe || right === "ORGANIZER" || right === "MEMBER_MANAGER";
}

/** The same person with the new rights, in both lists. */
export function replaced<P extends { id: string }>(people: readonly P[], person: P): P[] {
  return people.map((p) => (p.id === person.id ? person : p));
}
