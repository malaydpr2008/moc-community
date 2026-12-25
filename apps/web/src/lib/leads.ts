/** Who runs an event: a site admin or an event admin. The server decides; this only chooses what is shown. */

interface RoleLike {
  role: string;
  scope_festival_id?: string | null;
}

const WRITES = new Set(["JOURNALIST", "TRUSTED_WRITER"]);

type SessionLike = { is_global_admin?: boolean; profile?: { roles?: readonly RoleLike[] } | null };

/** Admins and journalists of an event choose the photos of its front page (ADR 0027). */
export function choosesPhotos(session: SessionLike, festivalId: string): boolean {
  return (
    leadsEvent(session, festivalId) ||
    (session.profile?.roles ?? []).some((r) => WRITES.has(r.role) && (!r.scope_festival_id || String(r.scope_festival_id) === String(festivalId)))
  );
}

export function leadsEvent(
  session: SessionLike,
  festivalId: string | null | undefined,
): boolean {
  if (session.is_global_admin) return true;
  return (session.profile?.roles ?? []).some(
    (r) =>
      r.role === "ADMIN" ||
      (r.role === "EVENT_ADMIN" &&
        (!r.scope_festival_id || !festivalId || String(r.scope_festival_id) === String(festivalId))),
  );
}
