/** Spec 013 story 7: news from ready lines. The rules of the writing page, without the page. */

import type { NewsKind, NewsSubject, PunchLine } from "@moc-community/api-client";

export const KINDS: readonly NewsKind[] = ["WINNER", "CLOSE", "STAGE", "MOMENT", "NOTICE"];

/** What each kind of news is about; nothing for a moment and a notice. */
export const ABOUT: Record<NewsKind, readonly NewsSubject["type"][]> = {
  WINNER: ["match", "category"],
  CLOSE: ["match"],
  STAGE: ["performance"],
  MOMENT: [],
  NOTICE: [],
};

export type Place = NewsSubject["values"][number]["place"];

/** The names a line of this kind can hold. */
export const PLACES: Record<NewsKind, readonly Place[]> = {
  WINNER: ["winner", "champion", "village", "game", "group", "score"],
  CLOSE: ["winner", "village", "game", "group", "score"],
  STAGE: ["name", "village", "game", "group"],
  MOMENT: [],
  NOTICE: [],
};

export const HEADING_MAX = 120;
export const BODY_MAX = 1500;
export const LINE_MAX = 160;

const PLACE = /\{([^{}]*)\}/g;

/** "{winner} wins" as pieces, so that a page can color the places. */
export function lineParts(text: string): { place: boolean; text: string }[] {
  return text
    .split(/(\{[^{}]*\})/)
    .filter(Boolean)
    .map((part) => (/^\{[^{}]*\}$/.test(part) ? { place: true, text: part.slice(1, -1) } : { place: false, text: part }));
}

function placesOf(text: string): string[] {
  return [...new Set([...text.matchAll(PLACE)].map((m) => m[1]))].sort();
}

/** The line with its names, or null when one of them is not known. */
export function fillLine(text: string, subject: NewsSubject | null, locale: string): string | null {
  const values = new Map<string, string>(
    (subject?.values ?? []).map((v) => [v.place, locale === "hi" ? v.text_hi || v.text : v.text || v.text_hi]),
  );
  if (placesOf(text).some((place) => !values.get(place))) return null;
  return text.replace(PLACE, (_, place: string) => values.get(place) ?? "");
}

export interface ReadyLine {
  id: string;
  text: string;
}

/** The lines to tap for this news, with their names filled in. */
export function linesFor(kind: NewsKind, subject: NewsSubject | null, lines: readonly PunchLine[], locale: string): ReadyLine[] {
  if (ABOUT[kind].length > 0 && !subject) return [];
  return lines
    .filter((line) => line.kind === kind)
    .flatMap((line) => {
      const text = fillLine(locale === "hi" ? line.text_hi : line.text, subject, locale);
      return text === null ? [] : [{ id: line.id, text }];
    });
}

/** The results or performances this kind of news can be about. */
export function subjectsFor(kind: NewsKind, subjects: readonly NewsSubject[]): NewsSubject[] {
  // A match that nobody played was not a close one.
  return subjects.filter((s) => ABOUT[kind].includes(s.type) && !(kind === "CLOSE" && s.walkover));
}

export interface NewsDraft {
  kind: NewsKind;
  subject: NewsSubject | null;
  line: string | null;
  heading: string;
  body: string;
  hasPhoto: boolean;
}

/** The first thing that is still missing, or null when the news can be sent. */
export function missing(draft: NewsDraft): "subject" | "line" | "photo" | "words" | null {
  if (ABOUT[draft.kind].length > 0 && !draft.subject) return "subject";
  if (!draft.hasPhoto && draft.kind !== "NOTICE") return "photo";
  if (!draft.line) return "line";
  if (!draft.hasPhoto && !draft.heading.trim() && !draft.body.trim()) return "words";
  return null;
}

/** The writer's own heading is the large one; the ready line then stands small above it. */
export function headline(
  post: { heading: string; line: string; line_hi: string },
  locale: string,
): { title: string; small: string } {
  const line = locale === "hi" ? post.line_hi || post.line : post.line || post.line_hi;
  return post.heading.trim() ? { title: post.heading.trim(), small: line } : { title: line, small: "" };
}

/** What is wrong with a line in the list of lines. The server checks the same. */
export function lineProblem(kind: NewsKind, text: string, textHi: string): "both_languages" | "unknown_place" | "places_differ" | null {
  if (!text.trim() || !textHi.trim()) return "both_languages";
  const known = new Set<string>(PLACES[kind]);
  for (const one of [text, textHi]) {
    if (placesOf(one).some((p) => !known.has(p)) || /[{}]/.test(one.replace(PLACE, ""))) return "unknown_place";
  }
  return placesOf(text).join() === placesOf(textHi).join() ? null : "places_differ";
}

/**
 * What to do with news waiting on the phone after the server answered.
 * "stop": nothing more can be sent now; "later": try this one again, but go on with the next.
 */
export function afterSending(status: number, code: string | undefined): "sent" | "stop" | "later" | { refused: string } {
  if (status >= 200 && status < 300) return "sent";
  // No internet, signed out (Django answers 403 without our code), or too many at once.
  if (status === 0 || status === 401 || status === 429 || (status === 403 && code !== "forbidden")) return "stop";
  if (status === 408 || status >= 500) return "later";
  if (status === 413) return { refused: "file_too_large" };
  if (status === 404) return { refused: "not_found" };
  return { refused: code || "failed" };
}
