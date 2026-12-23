/** Spec 041: what the page "Plan the days" does with the numbers before it asks the server. */
import type { PlanGame, PlanGameSettings, PlanSettings } from "@moc-community/api-client";

export const MOST_PLACES = 12;
export const MOST_MINUTES = 360;

/** Short ones go up by one minute, longer ones by five. */
export function stepMinutes(now: number, up: boolean): number {
  const step = now < 10 || (now === 10 && !up) ? 1 : 5;
  const next = up ? Math.floor(now / step) * step + step : Math.ceil(now / step) * step - step;
  return Math.min(MOST_MINUTES, Math.max(1, next));
}

/** Rest may be nothing at all. */
export const stepRest = (now: number, up: boolean) =>
  Math.min(180, Math.max(0, up ? Math.floor(now / 5) * 5 + 5 : Math.ceil(now / 5) * 5 - 5));

export function changeGame(s: PlanSettings, id: string, change: Partial<PlanGameSettings>): PlanSettings {
  return { ...s, games: s.games.map((g) => (g.id === id ? { ...g, ...change } : g)) };
}

export function changeDay(s: PlanSettings, day: number, change: Partial<PlanSettings["days"][number]>): PlanSettings {
  return { ...s, days: s.days.map((d, i) => (i === day - 1 ? { ...d, ...change } : d)) };
}

/** On or off; the last day of a game stays. */
export function toggleDay(days: readonly number[], day: number): number[] {
  const next = days.includes(day) ? days.filter((d) => d !== day) : [...days, day].sort((a, b) => a - b);
  return next.length ? next : [...days];
}

/** The games whose places this one may use: not one that borrows itself, and nobody borrows in a chain. */
export function lenders(s: PlanSettings, id: string): string[] {
  if (s.games.some((g) => g.same_as === id)) return [];
  return s.games.filter((g) => g.id !== id && !g.same_as).map((g) => g.id);
}

export const hoursOk = (s: PlanSettings) =>
  s.days.every((d) => d.start && d.end && d.end > d.start) &&
  (!s.lunch || Boolean(s.lunch.start && s.lunch.end && s.lunch.end > s.lunch.start));

/** Games with something to play first, in the order of the event. */
export function splitGames(games: readonly PlanGame[]): { played: PlanGame[]; empty: PlanGame[] } {
  return { played: games.filter((g) => g.items > 0), empty: games.filter((g) => g.items === 0) };
}

export const inHours = (minutes: number) => ({ hours: Math.floor(minutes / 60), minutes: minutes % 60 });
