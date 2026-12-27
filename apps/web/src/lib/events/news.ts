/**
 * Spec 013 story 7 and spec 080: the rules of news, without the pages. The site writes the story in both languages, and
 * what a person writes stands in the place of that.
 */

import type { MatchPublic, NewsFacts, NewsKind, NewsPost, NewsSubject, NewsWord, PunchLine } from "@moc-community/api-client";

import { hasWords, searchText, wordsOf } from "../find-words.ts";
import { pickField } from "../pick.ts";
import { eventDay } from "./dates.ts";

export const KINDS: readonly NewsKind[] = ["WINNER", "CLOSE", "STAGE", "COMING", "REPORT", "MOMENT", "NOTICE"];
/** Only a person knows what happened there. They can also be about nothing special. */
export const FREE: readonly NewsKind[] = ["MOMENT", "NOTICE"];

export type Place = NewsSubject["values"][number]["place"];

/** The names a line of this kind can hold. */
export const PLACES: Record<NewsKind, readonly Place[]> = {
  WINNER: ["winner", "champion", "village", "game", "group", "score"],
  CLOSE: ["winner", "village", "game", "group", "score"],
  STAGE: ["name", "village", "game", "group"],
  COMING: ["game", "group"],
  REPORT: [],
  MOMENT: ["name", "village", "game", "group"],
  NOTICE: ["game"],
};

export const HEADING_MAX = 120;
export const BODY_MAX = 1500;
export const LINE_MAX = 160;
export const CAPTION_MAX = 160;
/** The first one, and four more. */
export const PHOTOS_MAX = 5;

// ---- Ready lines -----------------------------------------------------------------------------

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
  const values = new Map<string, string>((subject?.values ?? []).map((v) => [v.place, pickField(locale, v, "text")]));
  if (placesOf(text).some((place) => !values.get(place))) return null;
  return text.replace(PLACE, (_, place: string) => values.get(place) ?? "");
}

export interface ReadyLine {
  id: string;
  line: string;
  line_hi: string;
}

/** The lines to tap for this news, with their names filled in. */
export function linesFor(kind: NewsKind | "", subject: NewsSubject | null, lines: readonly PunchLine[]): ReadyLine[] {
  return lines
    .filter((one) => one.kind === kind)
    .flatMap(({ id, text, text_hi }) => {
      const line = fillLine(text, subject, "en");
      const line_hi = fillLine(text_hi, subject, "hi");
      return line === null || line_hi === null ? [] : [{ id, line, line_hi }];
    });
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

// ---- Writing ---------------------------------------------------------------------------------

export const WORDS: readonly NewsWord[] = ["heading", "heading_hi", "body", "body_hi"];
export type Words = Record<NewsWord, string>;
export type Language = "en" | "hi";

/** What somebody has chosen and written. Everything else comes from the site, and follows it. */
export interface NewsDraft {
  /** Empty: nothing is chosen yet. */
  kind: NewsKind | "";
  subject: NewsSubject | null;
  /** Without it the line that the site suggests; empty: none. */
  line?: string;
  own: Partial<Words>;
}

export const EMPTY: NewsDraft = { kind: "", subject: null, own: {} };

/** What was kept on the phone: some close the page while the camera is open. */
export function draftFrom(kept: string | null): NewsDraft {
  try {
    const saved = JSON.parse(kept ?? "null") as Partial<NewsDraft> | null;
    if (!saved || !KINDS.includes(saved.kind as NewsKind)) return EMPTY;
    return { ...EMPTY, ...saved, subject: Array.isArray(saved.subject?.stories) ? saved.subject : null, own: saved.own ?? {} };
  } catch {
    return EMPTY;
  }
}

export interface Story extends Words {
  line: ReadyLine | null;
  /** All that fit. */
  lines: ReadyLine[];
  /** The words that are still those of the site: they follow the result until the story is posted. */
  siteWords: NewsWord[];
}

/** The story as it stands now. */
export function storyNow(draft: NewsDraft, lines: readonly PunchLine[]): Story {
  const ready = draft.subject?.stories.find((story) => story.kind === draft.kind);
  const fits = linesFor(draft.kind, draft.subject, lines);
  const wanted = draft.line ?? ready?.line;
  const word = (name: NewsWord) => draft.own[name] ?? ready?.[name] ?? "";
  return {
    heading: word("heading"),
    heading_hi: word("heading_hi"),
    body: word("body"),
    body_hi: word("body_hi"),
    line: fits.find((one) => one.id === wanted) ?? null,
    lines: fits,
    siteWords: WORDS.filter((name) => draft.own[name] === undefined && ready?.[name]),
  };
}

/** The first thing that is still missing, or null when the news can be sent. */
export function missing(draft: NewsDraft, story: Story, hasPhoto: boolean): "subject" | "photo" | "heading" | "words" | null {
  const free = draft.kind !== "" && FREE.includes(draft.kind);
  if (!draft.kind || (!draft.subject && !free)) return "subject";
  // "A moment from Net game" alone says nothing: there a person has to add something.
  const written = WORDS.some((name) => (free ? draft.own[name] : story[name])?.trim());
  if (!hasPhoto && !written && draft.kind !== "NOTICE") return "photo";
  if (!story.line && !story.heading.trim() && !story.heading_hi.trim()) return "heading";
  return hasPhoto || written ? null : "words";
}

/** The languages whose readers see something in the other one, because one of the two boxes is empty. */
export function emptyLanguages(words: Words): Language[] {
  const lacks = (own: NewsWord, other: NewsWord) => !words[own].trim() && Boolean(words[other].trim());
  return [
    ...(lacks("heading", "heading_hi") || lacks("body", "body_hi") ? (["en"] as const) : []),
    ...(lacks("heading_hi", "heading") || lacks("body_hi", "body") ? (["hi"] as const) : []),
  ];
}

/** Written in Hindi letters, for the most part. */
export function isHindi(text: string): boolean {
  const count = (letters: RegExp) => text.match(letters)?.length ?? 0;
  return count(/[\u0900-\u097f]/g) > count(/[a-z]/gi);
}

/** Hindi that somebody typed into the English box, while the Hindi one was not touched: it goes to its place. */
export function intoPlace(own: Partial<Words>): Partial<Words> {
  const next = { ...own };
  for (const name of ["heading", "body"] as const) {
    const text = next[name];
    if (text && isHindi(text) && next[`${name}_hi`] === undefined) {
      next[`${name}_hi`] = text;
      delete next[name];
    }
  }
  return next;
}

/** The words below a photo have one box. Its letters tell the language. */
export function captionIn(text: string): { caption: string; caption_hi: string } {
  const words = text.trim();
  return isHindi(words) ? { caption: "", caption_hi: words } : { caption: words, caption_hi: "" };
}

type Played = Pick<MatchPublic, "status" | "winner_registration_id" | "side_a_registration_id" | "side_b_registration_id">;

/** The site has a story ready about this match: somebody has won, or it has not begun and both sides are known. */
export function hasStory(match: Played): boolean {
  if (match.status === "SCHEDULED") return Boolean(match.side_a_registration_id && match.side_b_registration_id);
  return (match.status === "COMPLETED" || match.status === "WALKOVER") && Boolean(match.winner_registration_id);
}

/** Of the ready stories those with these words in their names, in either language. */
export function findStories(subjects: readonly NewsSubject[], typed: string): NewsSubject[] {
  const words = wordsOf(typed);
  return subjects.filter((s) => {
    const names = [s.title, s.title_hi, s.round_label, s.round_label_hi, ...s.values.flatMap((v) => [v.text, v.text_hi])];
    return hasWords(searchText(names), words);
  });
}

// ---- Reading ---------------------------------------------------------------------------------

type Headed = Partial<Pick<NewsPost, "heading" | "heading_hi" | "line" | "line_hi">>;

/** The heading is large, and the ready line stands below it. Without a heading the line is the headline. */
export function headline(post: Headed, locale: string): { title: string; small: string } {
  const heading = pickField(locale, post, "heading");
  const line = pickField(locale, post, "line");
  return heading ? { title: heading, small: line } : { title: line, small: "" };
}

/** What stands above a headline: the game. What is not over, and what everybody has to know, says that too. */
export function tagOf(post: Pick<NewsPost, "kind" | "game" | "game_hi">, locale: string, kindOf: (kind: NewsKind) => string): string {
  const game = pickField(locale, post, "game");
  if (!game) return kindOf(post.kind);
  return post.kind === "COMING" || post.kind === "NOTICE" ? `${kindOf(post.kind)}: ${game}` : game;
}

const READ_MS = 10 * 60_000;

/** When it was corrected, if people may have read it before. */
export function updatedAt({ posted_at, corrected_at }: Pick<NewsPost, "posted_at" | "corrected_at">): string {
  if (!posted_at || !corrected_at) return "";
  return Date.parse(corrected_at) - Date.parse(posted_at) >= READ_MS ? corrected_at : "";
}

/** The news of each event day together, in the order in which it came. */
export function byDay<P extends { posted_at: string | null }>(posts: readonly P[]): { day: string; posts: P[] }[] {
  const days: { day: string; posts: P[] }[] = [];
  for (const post of posts) {
    const day = post.posted_at ? eventDay(new Date(post.posted_at)) : "";
    const last = days[days.length - 1];
    if (last?.day === day) last.posts.push(post);
    else days.push({ day, posts: [post] });
  }
  return days;
}

type DayWinners = NonNullable<NewsFacts["day"]>["winners"];

/** "Net game (Juniors)", as the site writes it in the text of a day. */
export function groupTitle(group: DayWinners[number], locale: string): string {
  const [game, part] = [pickField(locale, group, "game"), pickField(locale, group, "group")];
  return part ? `${game} (${part})` : game;
}

/** The text of a day without the lines about its winners: they stand below it, each with a link and as they are now. */
export function withoutWinners(text: string, winners: DayWinners): string {
  const said = winners.flatMap((group) => [`${groupTitle(group, "en")}:`, `${groupTitle(group, "hi")}:`]);
  return text
    .split("\n")
    .filter((line) => !said.some((title) => line.startsWith(title)))
    .join("\n")
    .trim();
}

/** The one that a site admin put on top comes first, else the newest. */
export function withFirst<P extends { id: string }>(posts: readonly P[], pinned: P | null | undefined): P[] {
  return pinned ? [pinned, ...posts.filter((post) => post.id !== pinned.id)] : [...posts];
}

// ---- Sending ---------------------------------------------------------------------------------

/**
 * What to do with news after the server answered.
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
