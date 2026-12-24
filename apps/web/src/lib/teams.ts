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
  // Only letters and digits: "Lake View (North)" gives LN, not a bracket.
  const firsts = name
    .split(/\s+/)
    .map((word) => word.match(/[\p{L}\p{Nd}]/u)?.[0])
    .filter(Boolean);
  return (firsts[0] ?? "") + (firsts.length > 1 ? firsts[firsts.length - 1] : "");
}

/**
 * Spec 065: names typed or pasted one below the other, as in a notebook. A number, dash or dot in
 * front of a name is taken off; empty lines and repeated names are left out.
 */
export function nameLines(text: string): string[] {
  const seen = new Set<string>();
  const out: string[] = [];
  for (const line of text.split(/\r?\n/)) {
    const name = line
      .replace(/^\s*(?:\p{Nd}+\s*[.):\-–]|[-–•*])\s*/u, "")
      .replace(/\s+/g, " ")
      .trim();
    const key = name.toLowerCase();
    if (!name || seen.has(key)) continue;
    seen.add(key);
    out.push(name);
  }
  return out;
}

/** Who has a role that only one person may have. */
export function holderOf<T extends { roles: readonly string[] }>(players: readonly T[], code: string): T | undefined {
  return players.find((p) => p.roles.includes(code));
}

/** Give such a role to one player (or to nobody): whoever had it before loses it. */
export function giveRole<T extends { member_id: string; roles: readonly string[] }>(
  players: readonly T[],
  code: string,
  memberId: string,
): Array<{ member_id: string; roles: string[] }> {
  return players.map((p) => {
    const others = p.roles.filter((c) => c !== code);
    return { member_id: p.member_id, roles: p.member_id === memberId ? [...others, code] : others };
  });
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
