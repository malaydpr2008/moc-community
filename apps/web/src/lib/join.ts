/** Becoming a member: straight to Google, then only what the account does not know yet. */

export interface JoinProfile {
  full_name?: string | null;
  email?: string | null;
  phone?: string | null;
  /** They wrote the name themselves, so it is right, whatever it looks like. */
  name_given?: boolean;
}

export type JoinField = "name" | "phone";

/** A path on this site, or the first page: a link must never lead away from here. */
export function safePath(raw: string | null | undefined, fallback = "/"): string {
  if (!raw?.startsWith("/")) return fallback;
  const here = "https://here.test";
  try {
    // Read the way a browser reads it: it leaves out tabs and line breaks, and takes "\" for "/".
    return new URL(raw, here).origin === here ? raw : fallback;
  } catch {
    return fallback;
  }
}

/** The API address that starts the sign-in; "google" opens Google at once. */
export function signInHref(withProvider: "google" | "email", next: string, locale: string): string {
  return `/api/v1/auth/start/?${new URLSearchParams({ with: withProvider, next, lang: locale }).toString()}`;
}

/** The short page after sign-in, which goes on to `next` (with its language) by itself when nothing is missing. */
export function welcomePath(next: string, locale: string): string {
  return `${locale === "hi" ? "/hi" : ""}/welcome?next=${encodeURIComponent(next)}`;
}

/** Without a name from Google the account is called after the email address ("Asha98"), which is no name. */
export function missingFields(profile: JoinProfile): JoinField[] {
  const name = (profile.full_name ?? "").trim();
  const mailbox = (profile.email ?? "").split("@")[0]?.toLowerCase() ?? "";
  const madeUp = /[@\d]/.test(name) || (mailbox !== "" && name.toLowerCase() === mailbox);
  const noName = !name || (madeUp && !profile.name_given);
  return [...(noName ? (["name"] as const) : []), ...((profile.phone ?? "").trim() ? [] : (["phone"] as const))];
}
