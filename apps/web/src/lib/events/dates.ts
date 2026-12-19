/** Event dates as people read them (spec 015). Event dates are local dates in the samaj's time zone. */

export const COMMUNITY_TIME_ZONE = process.env.NEXT_PUBLIC_COMMUNITY_TIME_ZONE || "Asia/Kolkata";

/** Today as YYYY-MM-DD in the samaj's time zone. */
export function todayIso(now = new Date()): string {
  return new Intl.DateTimeFormat("en-CA", {
    timeZone: COMMUNITY_TIME_ZONE,
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
  }).format(now);
}

function toUtcDay(iso: string): number {
  const [y, m, d] = iso.split("-").map(Number);
  return Date.UTC(y ?? 1970, (m ?? 1) - 1, d ?? 1) / 86_400_000;
}

export function daysBetween(fromIso: string, toIso: string): number {
  return Math.round(toUtcDay(toIso) - toUtcDay(fromIso));
}

export function formatDate(locale: string, iso: string, withYear = true): string {
  const [y, m, d] = iso.split("-").map(Number);
  return new Intl.DateTimeFormat(locale === "hi" ? "hi-IN" : "en-IN", {
    day: "numeric",
    month: "short",
    ...(withYear ? { year: "numeric" } : {}),
    timeZone: "UTC",
  }).format(new Date(Date.UTC(y ?? 1970, (m ?? 1) - 1, d ?? 1)));
}

export function formatDateRange(
  locale: string,
  start: string | null | undefined,
  end: string | null | undefined,
): string {
  if (!start) return "";
  if (!end || end === start) return formatDate(locale, start);
  const sameYear = start.slice(0, 4) === end.slice(0, 4);
  return `${formatDate(locale, start, !sameYear)} – ${formatDate(locale, end)}`;
}

export type EventState =
  | { kind: "undated" }
  | { kind: "startsIn"; days: number }
  | { kind: "live"; day: number; of: number }
  | { kind: "finished" };

/** A plain state for an event: starts in N days, live (day X of Y), or finished. */
export function eventState(
  start: string | null | undefined,
  end: string | null | undefined,
  today = todayIso(),
): EventState {
  if (!start) return { kind: "undated" };
  const last = end || start;
  if (today < start) return { kind: "startsIn", days: daysBetween(today, start) };
  if (today > last) return { kind: "finished" };
  return { kind: "live", day: daysBetween(start, today) + 1, of: daysBetween(start, last) + 1 };
}
