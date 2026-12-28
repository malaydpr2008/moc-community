/**
 * Words, dates and times on the printed papers. One sheet can be in English, in Hindi, or in both. Pure: tested in plain
 * Node (paper-words.test.ts).
 *
 * The rows come from the papers' own answer of the server, which has no phone, date of birth, age, family name or note.
 */
import type { PaperworkPackResponse } from "@moc-community/api-client";

import { COMMUNITY_TIME_ZONE, formatDateRange } from "./dates.ts";
import { inLang, type DocumentLang } from "./document-lang.ts";
import { timeInWords } from "./event-home.ts";
import { sideWords, type GroupKind, type PaperSides } from "./papers.ts";
import { pick } from "../pick.ts";

export type PaperGameRow = PaperworkPackResponse["modules"][number];
export type PaperGroupRow = PaperGameRow["categories"][number];
export type PaperMatchRow = PaperGroupRow["matches"][number];
export type PaperPerson = PaperGroupRow["participants"][number];
export type PaperWinner = PaperGroupRow["winners"][number];
export type PaperScheduleRow = PaperworkPackResponse["schedule"][number];

export interface PaperEvent {
  slug: string;
  title: string;
  title_hi?: string | null;
  start_date?: string | null;
  end_date?: string | null;
}
/** Something with a name in both languages: a game, a group, an event. */
export interface Named {
  name?: string | null;
  name_hi?: string | null;
}

export type Say = (english: string | null | undefined, hindi: string | null | undefined) => string;
export const words =
  (lang: DocumentLang): Say =>
  (english, hindi) =>
    inLang(lang, english, hindi);

export const nameOf = (lang: DocumentLang, of: Named | null | undefined): string => (of ? inLang(lang, of.name, of.name_hi) : "");

/** Dates and times stand only once, also on a paper in both languages: everybody reads the numbers. */
const oneOf = (lang: DocumentLang): "en" | "hi" => (lang === "hi" ? "hi" : "en");

export const paperDates = (lang: DocumentLang, event: PaperEvent): string => formatDateRange(oneOf(lang), event.start_date, event.end_date);

/** In a narrow column a line may end between the day and the time, and not inside of them. */
const together = (text: string) => text.replace(/ /g, "\u00a0");

export const paperClock = (lang: DocumentLang, iso: string | null | undefined): string => (iso ? together(timeInWords(oneOf(lang), iso)) : "");

/** "Sat 2 Jan" of a moment in time. */
export function paperDay(lang: DocumentLang, iso: string | null | undefined): string {
  if (!iso) return "";
  const day = new Intl.DateTimeFormat(oneOf(lang) === "hi" ? "hi-IN" : "en-GB", {
    weekday: "short",
    day: "numeric",
    month: "short",
    timeZone: COMMUNITY_TIME_ZONE,
  });
  return together(day.format(new Date(iso)).replace(",", ""));
}

/** "Sat 2 Jan, 10:30 am" */
export const paperWhen = (lang: DocumentLang, iso: string | null | undefined): string =>
  iso ? `${paperDay(lang, iso)}, ${paperClock(lang, iso)}` : "";

/** "Saturday, 2 January" of a day `YYYY-MM-DD`, for the head of a day. */
export function paperLongDay(lang: DocumentLang, day: string): string {
  const at = new Date(`${day}T12:00:00Z`);
  const text = (tag: string) => new Intl.DateTimeFormat(tag, { weekday: "long", day: "numeric", month: "long", timeZone: "UTC" }).format(at);
  return inLang(lang, text("en-GB"), text("hi-IN"));
}

/** Who plays on this side, or which match decides it; empty while nobody can know. */
export function sideText(lang: DocumentLang, match: PaperSides | undefined, side: "a" | "b"): { text: string; known: boolean } {
  if (!match) return { text: "", known: false };
  const [english, hindi] = [sideWords("en", match, side), sideWords("hi", match, side)];
  return { text: inLang(lang, english.text, hindi.text), known: english.known };
}

export const roundText = (lang: DocumentLang, match: Pick<PaperMatchRow, "round_label" | "round_label_hi" | "round_number">): string =>
  inLang(lang, match.round_label || `Round ${match.round_number}`, match.round_label_hi || (match.round_label ? "" : `राउंड ${match.round_number}`));

/** Who serves after a point, in words for the sheet. */
export const SERVE_WORDS: Record<"RALLY" | "RALLY_WINNER" | "TWO_EACH", [string, string]> = {
  RALLY: [
    "The side that wins the point serves next. The sides take turns to begin a set.",
    "अंक जीतने वाला अगली सर्विस करेगा। सेट की शुरुआत दोनों पक्ष बारी-बारी से करेंगे।",
  ],
  RALLY_WINNER: [
    "The side that wins the point serves next. The winner of a set begins the next one.",
    "अंक जीतने वाला अगली सर्विस करेगा। सेट जीतने वाला अगला सेट शुरू करेगा।",
  ],
  TWO_EACH: [
    "Two serves for each side in turn, and one each when both are a point away from the end.",
    "दोनों पक्ष बारी-बारी से दो-दो सर्विस करेंगे; जब दोनों जीत से एक अंक दूर हों तो एक-एक।",
  ],
};

/** What somebody finds behind a code. Only what the page really shows. */
const BEHIND: Record<GroupKind | "event", [string, string]> = {
  event: ["live scores, results, the schedule, photos and news", "लाइव स्कोर, परिणाम, कार्यक्रम, फ़ोटो और समाचार"],
  matches: ["who plays, live scores and the winners", "कौन खेलेगा, लाइव स्कोर और विजेता"],
  race: ["who takes part, and who won", "कौन भाग ले रहा है और कौन जीता"],
  stage: ["who takes part, and what is on now", "कौन भाग ले रहा है और अभी क्या चल रहा है"],
};

export interface CodeWords {
  /** The largest line: the game, or the event. */
  name: string;
  /** The line that says what the code is for. */
  opens: string;
  /** The same without the name, where the name stands beside it. */
  behind: string;
}

/** The words beside a code to hang up, in one language. */
export function codeWords(locale: "en" | "hi", kind: GroupKind | "event", name: Named, group?: Named): CodeWords {
  const own = (of: Named | undefined) => (of ? pick(locale, of.name, of.name_hi) : "");
  const behind = BEHIND[kind][locale === "hi" ? 1 : 0];
  const title = own(name);
  const whose = [title, own(group)].filter(Boolean).join(", ");
  return {
    name: title,
    opens: locale === "hi" ? `इस कोड से ${whose} का पेज खुलता है: ${behind}।` : `This code opens the page of ${whose}: ${behind}.`,
    behind,
  };
}

/** The languages of a sheet that has a line for each. Hindi first, as in the head. */
export const linesOf = (lang: DocumentLang): ("en" | "hi")[] => (lang === "both" ? ["hi", "en"] : [lang]);
