/** Spec 019: how the live hub and the schedule talk about time and match states. */

const ZONE = process.env.NEXT_PUBLIC_COMMUNITY_TIME_ZONE || "Asia/Kolkata";

export type ItemState =
  | "live"
  | "waiting"
  | "upcoming"
  | "delayed"
  | "finished"
  | "cancelled";

/** The state a person sees for a match or a performance. */
export function itemState(item: { status?: string | null; delayed?: boolean; stale?: boolean }): ItemState {
  switch (item.status) {
    case "IN_PROGRESS":
    case "PERFORMING":
      return item.stale ? "waiting" : "live";
    case "COMPLETED":
    case "WALKOVER":
      return "finished";
    case "CANCELLED":
    case "ABSENT":
      return "cancelled";
    default:
      return item.delayed ? "delayed" : "upcoming";
  }
}

/** "10 s", "3 min", "2 h": how long ago, for "Updated 10 s ago". */
export function agoParts(fromIso: string | number, now = Date.now()): { unit: "s" | "min" | "h"; n: number } {
  const from = typeof fromIso === "number" ? fromIso : Date.parse(fromIso);
  const seconds = Math.max(0, Math.round((now - from) / 1000));
  if (seconds < 60) return { unit: "s", n: seconds };
  const minutes = Math.floor(seconds / 60);
  if (minutes < 60) return { unit: "min", n: minutes };
  return { unit: "h", n: Math.floor(minutes / 60) };
}

/** "11:30" in the samaj's time zone. */
export function clockTime(locale: string, iso: string | number | Date, withSeconds = false): string {
  return new Intl.DateTimeFormat(locale === "hi" ? "hi-IN" : "en-IN", {
    hour: "numeric",
    minute: "2-digit",
    ...(withSeconds ? { second: "2-digit" } : {}),
    timeZone: ZONE,
  }).format(new Date(iso));
}

/** The local day (YYYY-MM-DD) of a time, for grouping the schedule by day. */
export function dayOf(iso: string): string {
  return new Intl.DateTimeFormat("en-CA", {
    timeZone: ZONE,
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
  }).format(new Date(iso));
}

/** "Sat 2 Jan" for a schedule day heading. */
export function dayLabel(locale: string, day: string): string {
  const [y, m, d] = day.split("-").map(Number);
  return new Intl.DateTimeFormat(locale === "hi" ? "hi-IN" : "en-IN", {
    weekday: "short",
    day: "numeric",
    month: "short",
    timeZone: "UTC",
  }).format(new Date(Date.UTC(y ?? 1970, (m ?? 1) - 1, d ?? 1)));
}

/** A datetime-local input value ("2027-01-02T11:30") in the samaj's time zone, and back. */
export function toLocalInput(iso: string | null | undefined): string {
  if (!iso) return "";
  const parts = new Intl.DateTimeFormat("en-CA", {
    timeZone: ZONE,
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
    hourCycle: "h23",
  }).formatToParts(new Date(iso));
  const get = (type: string) => parts.find((p) => p.type === type)?.value ?? "00";
  return `${get("year")}-${get("month")}-${get("day")}T${get("hour")}:${get("minute")}`;
}

/** The inverse of toLocalInput: the samaj's local time typed in the form, as an ISO time. */
export function fromLocalInput(value: string): string | null {
  if (!value) return null;
  const [date, time] = value.split("T");
  const [y, m, d] = (date ?? "").split("-").map(Number);
  const [hh, mm] = (time ?? "").split(":").map(Number);
  const guess = Date.UTC(y ?? 1970, (m ?? 1) - 1, d ?? 1, hh ?? 0, mm ?? 0);
  // Find the zone's offset at that moment and correct the guess by it.
  const shown = toLocalInput(new Date(guess).toISOString());
  const [sd, st] = shown.split("T");
  const [sy, sm, sdd] = (sd ?? "").split("-").map(Number);
  const [sh, smin] = (st ?? "").split(":").map(Number);
  const shownUtc = Date.UTC(sy ?? 1970, (sm ?? 1) - 1, sdd ?? 1, sh ?? 0, smin ?? 0);
  return new Date(guess - (shownUtc - guess)).toISOString();
}
