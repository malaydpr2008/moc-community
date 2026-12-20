/** Spec 017: pure helpers for teams and squads. */

export type RoleDef = { code?: string; en: string; hi: string; one?: boolean };

/** A team role's name in the reader's language (the other language if one is blank). */
export function roleLabel(roles: readonly RoleDef[], code: string, locale: string): string {
  const role = roles.find((r) => r.code === code);
  if (!role) return code;
  return (locale === "hi" ? role.hi || role.en : role.en || role.hi) || code;
}

/** Turn one role on or off for a player (the server moves a one-holder role from its old holder). */
export function toggleRole(current: readonly string[], code: string): string[] {
  return current.includes(code) ? current.filter((c) => c !== code) : [...current, code];
}

/** Squad order: captain first, then vice-captain, then by name. */
export function squadOrder<T extends { full_name: string; roles: readonly string[] }>(
  players: readonly T[],
  roles: readonly RoleDef[],
): T[] {
  const rank = (p: T) => {
    const i = roles.findIndex((r) => r.one && r.code && p.roles.includes(r.code));
    return i === -1 ? roles.length : i;
  };
  return [...players].sort((a, b) => rank(a) - rank(b) || a.full_name.localeCompare(b.full_name));
}

export function initials(name: string): string {
  const parts = name.trim().split(/\s+/).filter(Boolean);
  return (parts[0]?.[0] ?? "") + (parts.length > 1 ? parts[parts.length - 1][0] : "");
}

type EntryPickPlayer = { member_id: string; in_entry: boolean; in_squad: boolean; other_team?: string | null };

/**
 * Who is ticked on the entry page: the entry's players once entered; before that, the squad
 * (not those already in another team), up to the group's limit.
 */
export function entryPick(players: readonly EntryPickPlayer[], max: number | null | undefined, entered: boolean): Set<string> {
  if (entered) return new Set(players.filter((p) => p.in_entry).map((p) => p.member_id));
  const free = players.filter((p) => p.in_squad && !p.other_team).map((p) => p.member_id);
  return new Set(max ? free.slice(0, max) : free);
}
