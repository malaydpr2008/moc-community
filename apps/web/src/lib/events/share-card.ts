/**
 * Spec 078: what a link says in a message: a picture (`card-layout.ts` draws it) with a title and a text below it.
 * A message stays as it was sent. So a score has its time beside it, and nothing says "today". Pure: tested in plain Node.
 */
import type {
  CoverageLink,
  FestivalList,
  LinkPhoto,
  LiveFeed,
  LiveItem,
  MatchScorecard,
  NewsPost,
  PersonCard,
  ProgrammeCard,
} from "@moc-community/api-client";

import { sideName } from "../draw.ts";
import { pick, pickField } from "../pick.ts";
import { scoreDigits, type ScoreView, scoreView } from "../score-view.ts";
import type { CardRow, ShareCard } from "./card-layout.ts";
import { COMMUNITY_TIME_ZONE, formatDateRange } from "./dates.ts";
import { bigDate, dayAndTime, timeInWords } from "./event-home.ts";
import { programmeOf } from "./link-words.ts";
import { chaseFrom, keepPolling } from "./live-score.ts";
import { resultLine, sideOf, wordsOf } from "./match-words.ts";
import { headline } from "./news.ts";
import type { Organization } from "./organization.ts";

/** `useTranslations()` or `getTranslations()`, for all texts. */
type Say = (key: string, values?: Record<string, string | number>) => string;

/** What all cards of an event have in common. */
export interface Around {
  locale: string;
  say: Say;
  /** The event, and the logo of who runs it. */
  event: string;
  logo: string | null;
  foot: ShareCard["foot"];
  now: Date;
  /** The event is over: nothing is on any more, also when somebody forgot to end a match. */
  over: boolean;
}

export interface LinkCard {
  /** What the page is called; `title` can have a score in it. */
  page: string;
  title: string;
  text: string;
  picture: ShareCard;
}

type Maybe = string | null | undefined | false;
const said = (parts: readonly Maybe[], by = " · ") => parts.filter(Boolean).join(by);
const texts = (...parts: Maybe[]) => parts.flatMap((part) => part || []);

const common = ({ event, logo, foot }: Around) => ({ event, logo, foot });

/** Everybody gets the photo from here; `size=small` is too small for the picture. */
export const photoPath = ({ kind, id, key }: LinkPhoto) => `/api/v1/${kind === "NEWS" ? `news/${id}/photo` : `entry-photos/${id}`}/${key ? `?v=${key}` : ""}`;

const photosOf = (...photos: (LinkPhoto | null)[]) => photos.flatMap((photo) => (photo ? [photoPath(photo)] : []));

/** "Asha", "Asha and Ravi", "Asha, Ravi and 2 more" */
function together(names: readonly string[], say: Say): string {
  const [a = "", b = ""] = names;
  if (names.length > 2) return say("coverage.many", { a, b, count: names.length - 2 });
  return b ? say("coverage.two", { a, b }) : a;
}

/** "Sat, 2 January, 5:30 pm": on which day of the weekend is what people ask first. */
function weekdayAndTime(locale: string, iso: string): string {
  const day = new Intl.DateTimeFormat(locale === "hi" ? "hi-IN" : "en-IN", { weekday: "short", timeZone: COMMUNITY_TIME_ZONE }).format(new Date(iso));
  return `${day}, ${dayAndTime(locale, iso)}`;
}

// ---- News ------------------------------------------------------------------------------------

/** The heading, the words and the photo of the story, and the time of what has not begun. */
export function newsCard(post: NewsPost, around: Around): LinkCard {
  const { locale, say } = around;
  const { title, small } = headline(post, locale);
  const when = said([!around.over && post.begins_at && weekdayAndTime(locale, post.begins_at), pickField(locale, post, "place")], ", ");
  const words = (pickField(locale, post, "body") || small).replace(/\s*\n\s*/g, " · ");
  return {
    page: title,
    title,
    text: said([when, words, around.event]),
    picture: {
      ...common(around),
      tag: { text: say(`news.kind.${post.kind}`), tone: post.kind === "WINNER" || post.kind === "CLOSE" ? "win" : "plain" },
      over: pickField(locale, post, "game"),
      title,
      text: texts(when, words),
      // A photo for members only stays out: the whole chat sees the picture.
      photos: post.photo === "EVERYONE" ? photosOf({ kind: "NEWS", id: post.id, key: post.photo_key }) : [],
    },
  };
}

// ---- Matches ---------------------------------------------------------------------------------

type Two<T> = readonly [T, T];
const MOST_SETS = 5;

interface Numbers {
  /** What stands large beside each side. */
  main: Two<string>;
  cells: Two<string[]>;
  heads: string[];
  /** "Set 3: 12–9" while it is being played. */
  now: string;
  set: number;
}

/** The numbers of a match, each for its own side. */
function numbersOf(score: ScoreView | null, say: Say): Numbers {
  const none: Numbers = { main: ["", ""], cells: [[], []], heads: [], now: "", set: 0 };
  if (!score) return none;
  if (score.kind === "points") return { ...none, main: [String(score.points[0]), String(score.points[1])] };
  if (score.kind === "innings") {
    const main = score.sides.map((s) => (s ? `${s.runs}/${s.wickets}` : "")) as [string, string];
    const cells = score.sides.map((s) => [s ? say("scoreBoard.overs", { overs: s.overs }) : say("scoreBoard.notBatted")]) as [string[], string[]];
    return { ...none, main, cells };
  }
  const { won, set, points, playing } = score;
  const all = playing && score.sets.length < set ? [...score.sets, { a: points[0], b: points[1] }] : score.sets;
  const running = playing ? set : 0;
  // While there is only one set, "0" for the sets that are won would hide the points.
  if (all.length < 2) return { ...none, main: [String(points[0]), String(points[1])], set: running };
  const shown = all.slice(-MOST_SETS);
  const first = all.length - shown.length + 1;
  return {
    main: [String(won[0]), String(won[1])],
    cells: [shown.map((s) => String(s.a)), shown.map((s) => String(s.b))],
    heads: [...shown.map((_, i) => say("scoreBoard.setN", { n: first + i })), say("coverage.sets")],
    now: playing ? `${say("scoreBoard.setN", { n: set })}: ${points[0]}–${points[1]}` : "",
    set: running,
  };
}

/** "Asha vs Ravi" */
export const versusOf = (names: Two<string>, say: Say) => names.join(` ${say("live.schedule.vs")} `);

/** "Nayagaon 64/3, Devpura 61/8" or "Asha 18–11 Ravi" */
function scoreInWords(names: Two<string>, score: ScoreView | null, { main }: Numbers, say: Say): string {
  if (!score) return versusOf(names, say);
  if (score.kind !== "innings") return `${names[0]} ${main[0]}–${main[1]} ${names[1]}`;
  return names.map((name, i) => said([name, main[i]], " ")).join(", ");
}

/** For the message with a link to a match that is on. */
export const scoreTitle = (names: Two<string>, score: ScoreView | null, say: Say) => scoreInWords(names, score, numbersOf(score, say), say);

/** Everything of the board that comes from the names and the score. */
function boardOf(names: Two<string>, numbers: Numbers, say: Say, winner = ""): Pick<ShareCard, "rows" | "heads" | "versus" | "running"> {
  const row = (i: 0 | 1): CardRow => ({
    name: names[i],
    cells: numbers.cells[i],
    score: numbers.main[i],
    won: winner === (i ? "B" : "A"),
    lost: winner === (i ? "A" : "B"),
  });
  const scored = Boolean(numbers.main[0] || numbers.main[1]);
  return { rows: [row(0), row(1)], heads: numbers.heads, versus: scored || winner ? "" : say("live.schedule.vs"), running: Boolean(numbers.now) };
}

export function matchCard(data: MatchScorecard, around: Around): LinkCard {
  const { locale, say, over } = around;
  const { match: m } = data;
  const names: Two<string> = [sideOf(data, "A", locale, say), sideOf(data, "B", locale, say)];
  const versus = versusOf(names, say);
  const programme = said([pickField(locale, m, "module_name"), pickField(locale, m, "category_name"), pickField(locale, m, "round_label")]);
  const place = m.court_or_table ?? "";
  const head = { ...common(around), over: programme };

  if (m.status === "IN_PROGRESS" && !over) {
    const time = timeInWords(locale, around.now.toISOString());
    const score = scoreView(m.score_payload);
    const numbers = numbersOf(score, say);
    const chase = chaseFrom(m.score_payload);
    const live = (m.score_payload as { live?: { batting_side?: string } } | null)?.live;
    const need = chase && say("cards.need", { name: names[live?.batting_side === "B" ? 1 : 0], runs: chase.need, balls: chase.balls });
    return {
      page: versus,
      title: scoreInWords(names, score, numbers, say),
      text: said([need, numbers.now, score ? say("cards.scoreAt", { time }) : say("eventHome.onNow"), programme, around.event]),
      picture: {
        ...head,
        tag: { text: say("cards.live", { time }), tone: "live" },
        ...boardOf(names, numbers, say),
        end: need || (numbers.set ? say("scoreBoard.playing", { n: numbers.set }) : place),
      },
    };
  }

  if (keepPolling(m.status)) {
    const when = m.scheduled_at && !over ? weekdayAndTime(locale, m.scheduled_at) : "";
    const end = over ? "" : said([when, place]);
    return {
      page: versus,
      title: versus,
      text: said([end, programme, around.event]),
      picture: { ...head, tag: over ? undefined : { text: say("cards.upcoming"), tone: "plain" }, ...boardOf(names, numbersOf(null, say), say), end },
    };
  }

  const cancelled = m.status === "CANCELLED";
  const result = cancelled ? say("events.matchStatus.CANCELLED") : resultLine(data, locale, say);
  const winner = cancelled ? "" : (m.winner_side ?? "");
  const digits = m.status === "COMPLETED" ? scoreDigits(m.score_payload, winner) : "";
  // The digits begin with the winner, so only the other name stands beside them.
  const against = winner && digits ? say("coverage.against", { game: digits, name: names[winner === "A" ? 1 : 0] }) : said([versus, digits]);
  const photos = photosOf(data.photo);
  const tag: ShareCard["tag"] = cancelled ? { text: result, tone: "plain" } : { text: say("cards.result"), tone: "win" };
  return {
    page: versus,
    title: cancelled ? versus : result || versus,
    text: said([cancelled ? result : result ? against : digits, wordsOf(data, say), programme, around.event]),
    picture:
      photos.length && result
        ? { ...head, tag, title: result, text: texts(against), photos }
        : { ...head, tag, ...boardOf(names, numbersOf(cancelled ? null : scoreView(m.score_payload), say), say, winner), end: cancelled ? "" : result },
  };
}

// ---- Photos, winners, participants, programmes -------------------------------------------------

const placeTag = (rank: number, say: Say): ShareCard["tag"] => ({ text: say("cards.place", { rank }), tone: "win" });

/** One photo of a participant. Others may stand with it on its page, but this one was sent. */
export function photoCard({ card, photo, rank }: CoverageLink, around: Around): LinkCard {
  const { locale, say } = around;
  const [one] = card.photos;
  const name = pickField(locale, one, "name");
  const village = pickField(locale, one, "village");
  const programme = programmeOf(card, locale);
  const title = said([name, programme]);
  return {
    page: title,
    title,
    text: said([rank ? say("cards.place", { rank }) : "", village, around.event]),
    picture: {
      ...common(around),
      tag: rank ? placeTag(rank, say) : { text: say("cards.participant"), tone: "plain" },
      over: programme,
      title: name,
      text: texts(village),
      photos: photosOf(photo),
      whole: true,
    },
  };
}

export function winnersCard({ card, photo }: CoverageLink, around: Around): LinkCard {
  const { locale, say } = around;
  const places = (card.winners?.places ?? []).map((p) => ({ rank: p.rank, name: pickField(locale, p, "name"), note: pickField(locale, p, "village") }));
  const first = places.filter((p) => p.rank === 1).map((p) => p.name);
  const others = places.filter((p) => p.rank !== 1).map((p) => say("eventHome.placeName", { rank: p.rank, name: p.name }));
  const programme = programmeOf(card, locale);
  const [game, group] = [pickField(locale, card, "game"), pickField(locale, card, "group")];
  const page = said([say("coverage.winners"), programme], ": ");
  return {
    page,
    title: first.length ? say("cards.wins", { count: first.length, name: together(first, say), programme }) : page,
    text: said([others.join(", "), around.event]),
    picture: {
      ...common(around),
      tag: { text: say("coverage.winners"), tone: "win" },
      over: group,
      title: game,
      places,
      photos: photosOf(photo),
    },
  };
}

/** One participant: the best place they got, or what they take part in and when it is their turn. */
export function personCard(person: PersonCard, around: Around): LinkCard {
  const { locale, say } = around;
  const name = pickField(locale, person, "name");
  const village = pickField(locale, person, "village");
  const programmes = person.entries.map((e) => {
    const game = pickField(locale, e, "game");
    return { rank: e.rank, game, name: said([game, pickField(locale, e, "group")], ", ") };
  });
  const best = programmes.filter((p) => p.rank).sort((a, b) => (a.rank ?? 0) - (b.rank ?? 0))[0];
  const first = best ?? (programmes.length === 1 ? programmes[0] : undefined);
  // Of many programmes the groups would fill the whole card.
  const others = [...new Set(programmes.map((p) => p.game))].filter((game) => game !== first?.game).join(", ");
  const next = person.next && !around.over ? said([dayAndTime(locale, person.next.at), pickField(locale, person.next, "place")], ", ") : "";
  const time = timeInWords(locale, around.now.toISOString());
  const on = person.on_now && !around.over;
  return {
    page: name,
    title: name,
    text: said([best?.rank ? say("cards.place", { rank: best.rank }) : "", first?.name, others, village, next, around.event]),
    picture: {
      ...common(around),
      tag: best?.rank ? placeTag(best.rank, say) : on ? { text: say("cards.live", { time }), tone: "live" } : { text: say("cards.participant"), tone: "plain" },
      over: first?.name,
      title: name,
      text: texts(others, village, next),
      photos: photosOf(person.photo),
      initial: firstLetter(name),
    },
  };
}

/** As people read it: "श्री" is one letter. */
const firstLetter = (name: string) => new Intl.Segmenter("hi", { granularity: "grapheme" }).segment(name.trim())[Symbol.iterator]().next().value?.segment ?? "";

/** A programme or a game: on now, when it is, or who won. */
export function programmeCard(programme: ProgrammeCard, around: Around): LinkCard {
  const { locale, say, over } = around;
  const game = pickField(locale, programme, "game");
  const about = pickField(locale, programme, "about");
  const entries = programme.entries ? say("cards.entries", { count: programme.entries }) : "";
  const on = programme.on_now && !over;
  const next = programme.next && !over ? programme.next : null;
  const stage = on ? pickField(locale, programme, "on_stage") : "";
  const when = next ? dayAndTime(locale, next.at) : "";
  const place = pickField(locale, next, "place");
  const places = on || next ? [] : programme.winners.map((w) => ({ rank: w.rank, name: pickField(locale, w, "name"), note: pickField(locale, w, "group") }));
  // One group for all of them stands beside the tag.
  const group = places.every((p) => p.note === places[0]?.note) ? places[0]?.note : "";
  const tag: ShareCard["tag"] = on
    ? { text: stage ? say("cards.onStage") : say("cards.live", { time: timeInWords(locale, around.now.toISOString()) }), tone: "live" }
    : next
      ? { text: when, tone: "plain" }
      : places.length
        ? { text: say("coverage.winners"), tone: "win" }
        : undefined;
  const winners = places.map((p) => said([say("eventHome.placeName", { rank: p.rank, name: p.name }), p.note && `(${p.note})`], " ")).join(", ");
  return {
    page: game,
    title: game,
    text: said([on && (stage ? said([say("cards.onStage"), stage], ": ") : say("eventHome.onNow")), !on && said([when, place], ", "), winners, about, entries, around.event]),
    picture: {
      ...common(around),
      tag,
      over: group,
      title: game,
      text: places.length ? [] : texts(stage || (!on && place), about, entries),
      places: group ? places.map(({ rank, name }) => ({ rank, name })) : places,
      photos: photosOf(...programme.photos),
    },
  };
}

// ---- The event ---------------------------------------------------------------------------------

const MATCHES = 3;

const daysOf = (locale: string, start: string | null | undefined, end: string | null | undefined): string => {
  const date = bigDate(locale, start, end);
  // "31–2" of two months would say nothing.
  return date && start?.slice(0, 7) === (end || start)?.slice(0, 7) ? `${date.days} ${date.month}` : formatDateRange(locale, start, end);
};

function liveMatch(item: LiveItem, { locale, say }: Around) {
  const name = (en: string, hi: string) => sideName(pick(locale, en === "TBD" ? "" : en, hi), locale) || say("live.tbd");
  const names: Two<string> = [name(item.side_a_name, item.side_a_name_hi), name(item.side_b_name, item.side_b_name_hi)];
  const score = scoreView(item.score_payload);
  return { game: pickField(locale, item, "module_name"), over: said([pickField(locale, item, "module_name"), pickField(locale, item, "category_name"), pickField(locale, item, "round_label")]), names, score, numbers: numbersOf(score, say) };
}

/** What is on in the event right now, or null when nothing is. */
export function liveCard(feed: LiveFeed | null, around: Around): LinkCard | null {
  const { locale, say } = around;
  // A match that nobody touched for a while may be over long ago.
  const on = around.over ? [] : (feed?.live ?? []).filter((item) => !item.stale);
  // Those with a score say more.
  const matches = on.filter((item) => item.kind === "match").map((item) => liveMatch(item, around)).sort((a, b) => Number(!a.score) - Number(!b.score));
  const stage = on.find((item) => item.kind !== "match");
  if (!matches.length && !stage) return null;

  const time = timeInWords(locale, around.now.toISOString());
  const performer = pickField(locale, stage, "performer_name");
  const onStage = stage ? said([say("cards.onStage"), performer || pickField(locale, stage, "module_name")], ": ") : "";
  const lines = matches.slice(0, MATCHES).map((m) => said([m.game, scoreInWords(m.names, m.score, m.numbers, say)], ": "));
  const scored = matches.some((m) => m.score);
  const words = { page: around.event, title: around.event, text: said([...lines, onStage, scored && say("cards.scoreAt", { time })]) };
  const tag = { text: say("cards.live", { time }), tone: "live" } as const;
  const [first, second] = matches;
  if (!first) {
    return {
      ...words,
      picture: { ...common(around), tag, over: said([pickField(locale, stage, "module_name"), pickField(locale, stage, "category_name")], ", "), title: performer, text: texts(say("cards.onStage")) },
    };
  }
  if (!second) return { ...words, picture: { ...common(around), tag, over: first.over, ...boardOf(first.names, first.numbers, say), end: onStage } };
  const hidden = on.length - Math.min(MATCHES, matches.length);
  return {
    ...words,
    picture: {
      ...common(around),
      tag,
      matches: matches.slice(0, MATCHES).map((m) => ({ over: m.over, rows: [0, 1].map((i) => ({ name: m.names[i], score: m.numbers.main[i] })) as [CardRow, CardRow] })),
      more: hidden > 0 ? say("cards.more", { count: hidden }) : "",
    },
  };
}

/** The event itself: who invites, its days, its place and its picture. */
export function eventCard(event: FestivalList, organization: Organization, cover: string | null, around: Around): LinkCard {
  const { locale } = around;
  const host = pick(locale, organization.en, organization.hi);
  const days = daysOf(locale, event.start_date, event.end_date);
  const venue = pickField(locale, event, "venue");
  const about = pickField(locale, event, "description");
  return {
    page: around.event,
    title: around.event,
    text: said([days, venue, about.includes(host) ? "" : host, about]),
    picture: {
      ...common(around),
      event: host,
      logo: organization.picture,
      tag: days ? { text: days, tone: "plain" } : undefined,
      title: around.event,
      text: texts(venue, about),
      photos: cover ? [cover] : [],
    },
  };
}
