/** Follows kept on the device and the pieces phone alerts need (spec 019, Part C). Pure helpers. */

export const FOLLOWS_KEY = (slug: string) => `moc:follows:${slug}`;
/** Matches a visitor waits for on this device (spec 056). */
export const MATCHES_KEY = (slug: string) => `moc:match-alerts:${slug}`;
const ALERTS = "moc:alerts:";
export const ALERTS_KEY = (slug: string) => `${ALERTS}${slug}`;
const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

/** Read a stored list of registration ids, keeping only well-formed, unique ones (at most 200). */
export function parseIds(raw: string | null | undefined): string[] {
  if (!raw) return [];
  try {
    const value: unknown = JSON.parse(raw);
    if (!Array.isArray(value)) return [];
    const ids = value.filter((v): v is string => typeof v === "string" && UUID.test(v));
    return Array.from(new Set(ids)).slice(0, 200);
  } catch {
    return [];
  }
}

/** The events this phone gets alerts for. */
export function eventsWithAlerts(store: Pick<Storage, "length" | "key">): string[] {
  const keys = Array.from({ length: store.length }, (_, i) => store.key(i) ?? "");
  return keys.filter((key) => key.startsWith(ALERTS)).map((key) => key.slice(ALERTS.length));
}

/** Where this phone gets its alerts. Null when it gets none, or does not say so soon. */
export async function phoneAddress(limitMs = 1000): Promise<string | null> {
  const ask = async () => {
    const worker = await navigator.serviceWorker?.getRegistration();
    return (await worker?.pushManager?.getSubscription())?.endpoint ?? null;
  };
  const late = new Promise<null>((done) => setTimeout(() => done(null), limitMs));
  return Promise.race([ask().catch(() => null), late]);
}

/** Add the id when missing, remove it when present. */
export function toggleId(ids: readonly string[], id: string): string[] {
  return ids.includes(id) ? ids.filter((x) => x !== id) : [...ids, id];
}

/** The server's public key (base64url) as the bytes `pushManager.subscribe` wants. */
export function keyBytes(base64url: string): Uint8Array<ArrayBuffer> {
  const padded = base64url.replace(/-/g, "+").replace(/_/g, "/") + "=".repeat((4 - (base64url.length % 4)) % 4);
  const binary = atob(padded);
  const bytes = new Uint8Array(new ArrayBuffer(binary.length));
  for (let i = 0; i < binary.length; i++) bytes[i] = binary.charCodeAt(i);
  return bytes;
}

export type AlertSupport = "ok" | "install" | "unsupported";

/** Whether this browser can get alerts now; iPhones and iPads need the site added to the Home Screen first. */
export function alertSupport(env: {
  userAgent: string;
  maxTouchPoints: number;
  standalone: boolean;
  hasPush: boolean;
}): AlertSupport {
  const apple =
    /iPhone|iPad|iPod/.test(env.userAgent) || (/Macintosh/.test(env.userAgent) && env.maxTouchPoints > 1);
  if (apple && !env.standalone) return "install";
  return env.hasPush ? "ok" : "unsupported";
}
