/** Who runs an event: the owner, an Organizer or an event admin. The server decides; this only chooses what is shown. */

interface RoleLike {
  role: string;
  scope_festival_id?: string | null;
}

export function leadsEvent(
  session: { is_global_admin?: boolean; profile?: { roles?: readonly RoleLike[] } | null },
  festivalId: string | null | undefined,
): boolean {
  if (session.is_global_admin) return true;
  return (session.profile?.roles ?? []).some(
    (r) =>
      r.role === "ADMIN" ||
      ((r.role === "ORGANIZER" || r.role === "EVENT_ADMIN") &&
        (!r.scope_festival_id || !festivalId || String(r.scope_festival_id) === String(festivalId))),
  );
}
