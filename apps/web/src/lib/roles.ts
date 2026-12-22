/** Which events a member may run, from their role list (spec 019 Part D). Pure helpers. */

export type RoleLike = { role: string; scope_festival_id?: string | null; scope_module_id?: string | null };

export const EVENT_SCOPED_ROLES = ["ORGANIZER", "SCORER", "JUDGE", "EDITOR"] as const;

const MANAGERS = new Set(["ADMIN", "ORGANIZER"]);

/** `all` for site-wide Admins and Organizers; otherwise the events they organize (maybe none). */
export function manageScope(roles: readonly RoleLike[] | null | undefined): { all: boolean; eventIds: string[] } {
  const list = (roles ?? []).filter((r) => MANAGERS.has(r.role) && !r.scope_module_id);
  if (list.some((r) => !r.scope_festival_id)) return { all: true, eventIds: [] };
  return { all: false, eventIds: Array.from(new Set(list.map((r) => r.scope_festival_id as string))) };
}

export function canBeLimitedToEvent(role: string): boolean {
  return (EVENT_SCOPED_ROLES as readonly string[]).includes(role);
}

const MEMBER_STAFF = new Set(["ADMIN", "ORGANIZER", "MEMBER_MANAGER"]);

/** Spec 010: Admins, Organizers and Member managers add and edit member cards. */
export function isMemberStaff(roles: readonly RoleLike[] | null | undefined): boolean {
  return (roles ?? []).some((r) => MEMBER_STAFF.has(r.role));
}
