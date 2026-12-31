import type { PhotoChoice } from "@moc-community/api-client";

import { hasWords, searchText, wordsOf } from "../find-words.ts";

/** Spec 064: photos of the participants of stage programmes. */

/** What the one printed code of the event opens: there everybody chooses the participant. */
export const photosPath = (locale: string, slug: string): string =>
  `${locale === "hi" ? "/hi" : ""}/events/${slug}/photos`;

/** The same page, opened at one programme. The language comes from the link. */
export const programmePhotosHref = (slug: string, gameId: string): string => `/events/${slug}/photos?programme=${gameId}`;

/** An old number still leads to the person. */
export const personPath = (locale: string, slug: string, number: string): string =>
  `${locale === "hi" ? "/hi" : ""}/events/${slug}/people/${encodeURIComponent(number)}`;

const CLOSED = ["not_yet", "event_over", "no_photos_here", "you_are_stopped", "your_limit", "entry_full", "entry_gone"];
const REFUSED = [...CLOSED, "invalid_image", "file_too_large", "forbidden", "not_found"];

/** Which sentence says why something was not saved. */
export function photoProblem(status: number, code: unknown): string {
  if (status === 0) return "not_sent";
  if (REFUSED.includes(String(code))) return String(code);
  if (status === 401) return "signed_out";
  return status === 403 ? "forbidden" : status === 404 ? "not_found" : status === 429 ? "too_many" : "not_sent";
}

/** Sending the same photo again can help. */
export const canRetry = (problem: string): boolean => ["not_sent", "too_many", "signed_out"].includes(problem);

/** The next photo would be refused for the same reason, so it is not sent at all. */
export const stopsTheRest = (problem: string): boolean => CLOSED.includes(problem) || canRetry(problem);

/** The programmes to choose from, each once with all its groups, in the order of the event. */
export function programmesOf(choices: readonly PhotoChoice[]): PhotoChoice[] {
  const seen = new Set<string>();
  return choices.filter((c) => !seen.has(c.game_id) && seen.add(c.game_id));
}

/** The programme somebody chose in the list comes first on the page of the person. */
export function chosenFirst<T extends { entry_id: string }>(entries: readonly T[], chosen: string | null): T[] {
  return [...entries].sort((a, b) => Number(b.entry_id === chosen) - Number(a.entry_id === chosen));
}

/** Participants, or photos of them. Every typed word has to be in the name (either language) or the number. */
export function findChoices<T extends Pick<PhotoChoice, "game_id" | "name" | "name_hi" | "number">>(
  choices: readonly T[],
  text: string,
  programme = "",
): T[] {
  const words = wordsOf(text);
  return choices.filter(
    (c) =>
      (!programme || c.game_id === programme) &&
      (!words.length || hasWords(searchText([c.name, c.name_hi, c.number]), words)),
  );
}
