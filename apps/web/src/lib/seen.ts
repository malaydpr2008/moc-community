/**
 * What the person saw when they began to change something (ADR 0022). It travels with every save, so
 * that the server can tell whether somebody else changed the same thing meanwhile. Pure: tested in
 * plain Node.
 */

/** Somebody changed the same thing since it was shown here. Nothing was saved. */
export const CHANGED_MEANWHILE = "changed_meanwhile";

export type Shown = object | null | undefined;

/**
 * The values behind the fields of a save. A field the page never had is left out: nobody can say
 * what the person saw there. With `none` the page showed that there is nothing yet.
 */
export function seenValues(payload: Record<string, unknown>, shown: Shown, none = false): Record<string, unknown> {
  const seen: Record<string, unknown> = {};
  for (const key of Object.keys(payload)) {
    const value = shown ? (shown as Record<string, unknown>)[key] : none ? null : undefined;
    if (value !== undefined) seen[key] = value;
  }
  return seen;
}

/** The copy on the phone after such a refusal: as it was, with what counts on the server now. */
export function withCurrent(
  before: Record<string, unknown>,
  current: Record<string, unknown> | null | undefined,
  server: { id?: string | null; version?: number | null },
): Record<string, unknown> {
  const now: Record<string, unknown> = { ...before, ...(current ?? {}) };
  if (server.version) now.version = server.version;
  if (server.id && "id" in before) now.id = server.id;
  return now;
}
