/**
 * Spec 037 (FR-001 to FR-003): choosing a birth date by tapping decade, year, month and day.
 * Dates are plain "YYYY-MM-DD" texts; nothing here depends on the phone's time zone.
 */

export interface DateParts {
  year: number;
  month: number;
  day: number;
}

const ISO = /^(\d{4})-(\d{2})-(\d{2})$/;
const OLDEST = 110;

const pad = (n: number, size = 2) => String(n).padStart(size, "0");

export function daysInMonth(year: number, month: number): number {
  return new Date(Date.UTC(year, month, 0)).getUTCDate();
}

export function readIso(iso: string | null | undefined): DateParts | null {
  const found = ISO.exec((iso ?? "").trim());
  if (!found) return null;
  const [year, month, day] = [Number(found[1]), Number(found[2]), Number(found[3])];
  if (month < 1 || month > 12 || day < 1 || day > daysInMonth(year, month)) return null;
  return { year, month, day };
}

export function toIso({ year, month, day }: DateParts): string {
  return `${pad(year, 4)}-${pad(month)}-${pad(day)}`;
}

/** The first year of each decade, the newest first: children and young players are most entries. */
export function decades(today: string): number[] {
  const year = readIso(today)?.year ?? 2000;
  const newest = Math.floor(year / 10) * 10;
  const oldest = Math.floor((year - OLDEST) / 10) * 10;
  return Array.from({ length: (newest - oldest) / 10 + 1 }, (_, i) => newest - i * 10);
}

/** Nobody is born after today, so later years, months and days are not offered. */
export function yearsOf(decade: number, today: string): number[] {
  const last = readIso(today)?.year ?? decade + 9;
  return Array.from({ length: 10 }, (_, i) => decade + i).filter((y) => y <= last);
}

export function monthsOf(year: number, today: string): number[] {
  const now = readIso(today);
  const last = now && now.year === year ? now.month : 12;
  return Array.from({ length: last }, (_, i) => i + 1);
}

export function daysOf(year: number, month: number, today: string): number[] {
  const now = readIso(today);
  const last =
    now && now.year === year && now.month === month ? now.day : daysInMonth(year, month);
  return Array.from({ length: last }, (_, i) => i + 1);
}

export function monthName(month: number, locale: string, style: "long" | "short" = "long"): string {
  return new Intl.DateTimeFormat(locale === "hi" ? "hi-IN" : "en-IN", {
    month: style,
    timeZone: "UTC",
  }).format(new Date(Date.UTC(2000, month - 1, 1)));
}

/** "5 March 1998": with the month as a word, day and month cannot be swapped. */
export function dateInWords(iso: string | null | undefined, locale: string): string {
  const parts = readIso(iso);
  return parts ? `${parts.day} ${monthName(parts.month, locale)} ${parts.year}` : "";
}

/** Where the arrow keys go in a grid of buttons; null when the key does something else. */
export function gridStep(key: string, at: number, count: number, columns: number): number | null {
  const next = {
    ArrowRight: at + 1,
    ArrowLeft: at - 1,
    ArrowDown: at + columns,
    ArrowUp: at - columns,
    Home: 0,
    End: count - 1,
  }[key];
  if (next === undefined) return null;
  return next >= 0 && next < count ? next : at;
}
