import assert from "node:assert/strict";
import { test } from "node:test";

import type { CoverageLink, FestivalList, LiveFeed, LiveItem, MatchScorecard, NewsPost, PersonCard, ProgrammeCard } from "@moc-community/api-client";

import {
  type Around,
  eventCard,
  type LinkCard,
  liveCard,
  matchCard,
  newsCard,
  personCard,
  photoCard,
  programmeCard,
  scoreTitle,
  winnersCard,
} from "./share-card.ts";

const say = (key: string, values: Record<string, string | number> = {}) => (key === "live.schedule.vs" ? "vs" : [key, ...Object.values(values)].join(" "));
/** 4:12 in the afternoon at home. */
const now = new Date("2027-01-02T10:42:00Z");
const around = (more: Partial<Around> = {}): Around => ({ locale: "en", say, event: "Mela", logo: "/media/logo.png", foot: ["Our site", "What it is"], now, over: false, ...more });
const LIVE = { text: "cards.live 4:12 pm", tone: "live" };

// ---- News ----------------------------------------------------------------------------------------

const post = (more: Partial<NewsPost> = {}) =>
  ({ id: "n1", kind: "WINNER", game: "Badminton", game_hi: "बैडमिंटन", heading: "", body: "", line: "Avani wins", line_hi: "अवनी जीती", photo: "EVERYONE", ...more }) as NewsPost;

test("news has the journalist's heading, words and photo", () => {
  const card = newsCard(post({ heading: "Avani lifts the cup", body: "What a last set." }), around());
  assert.deepEqual([card.title, card.text], ["Avani lifts the cup", "What a last set. · Mela"]);
  const { picture } = card;
  assert.deepEqual([picture.event, picture.logo, picture.foot], ["Mela", "/media/logo.png", ["Our site", "What it is"]]);
  assert.deepEqual([picture.tag, picture.over, picture.title, picture.text], [{ text: "news.kind.WINNER", tone: "win" }, "Badminton", "Avani lifts the cup", ["What a last set."]]);
  assert.deepEqual(picture.photos, ["/api/v1/news/n1/photo/"]);
});

test("news says in the language of the link what is there in it, and when something begins", () => {
  const both = post({ heading: "Coming up: Songs", heading_hi: "आगे: गीत", body: "Participants: 9.\nBring a friend.", body_hi: "", kind: "COMING", begins_at: "2027-01-03T06:00:00Z", place: "Main hall", place_hi: "मुख्य हॉल", photo_key: "ab12" });
  const card = newsCard(both, around());
  assert.deepEqual([card.title, card.text], ["Coming up: Songs", "Sun, 3 January, 11:30 am, Main hall · Participants: 9. · Bring a friend. · Mela"]);
  assert.deepEqual(card.picture.text, ["Sun, 3 January, 11:30 am, Main hall", "Participants: 9. · Bring a friend."]);
  assert.deepEqual(card.picture.photos, ["/api/v1/news/n1/photo/?v=ab12"]);
  const hindi = newsCard(both, around({ locale: "hi" }));
  assert.equal(hindi.title, "आगे: गीत");
  // Words in one language only are shown to everybody.
  assert.ok(hindi.text.includes("मुख्य हॉल") && hindi.text.includes("Bring a friend."));
});

test("without an own heading the ready line is large, and without words nothing is said twice", () => {
  assert.deepEqual([newsCard(post(), around({ locale: "hi" })).title, newsCard(post(), around()).text], ["अवनी जीती", "Mela"]);
  // The ready line stands below the heading when there are no other words.
  assert.deepEqual(newsCard(post({ heading: "Champion!" }), around()).picture.text, ["Avani wins"]);
});

test("a photo for members only is not in the picture, which a whole chat sees", () => {
  for (const photo of ["MEMBERS", "NONE"] as const) assert.deepEqual(newsCard(post({ photo: photo as NewsPost["photo"] }), around()).picture.photos, []);
});

// ---- Matches -------------------------------------------------------------------------------------

type Match = Partial<MatchScorecard["match"]>;
const page = (match: Match, more: Partial<MatchScorecard> = {}): MatchScorecard =>
  ({
    match: { side_a_name: "Reds", side_b_name: "Blues", status: "COMPLETED", winner_side: "A", module_name: "Tug", module_name_hi: "रस्सा", category_name: "Juniors", round_label: "Final", court_or_table: "Ground A", ...match },
    side_a_name_hi: "लाल",
    side_b_name_hi: "",
    words: "",
    photo: null,
    ...more,
  }) as MatchScorecard;
const match = (one: Match, more: Partial<MatchScorecard> = {}, where: Partial<Around> = {}) => matchCard(page(one, more), around(where));
const board = ({ picture }: LinkCard) => (picture.rows ?? []).map((r) => [r.name, ...(r.cells ?? []), r.score].filter(Boolean).join(" "));

const innings = { innings: [{ side: "A", runs: 64, wickets: 3, overs: "8.3" }, { side: "B", runs: 61, wickets: 8, overs: "10.0" }] };
const sets = (list: [number, number][], won: [number, number], more: object = {}) => ({ sets: list.map(([a, b]) => ({ a, b })), sets_won_a: won[0], sets_won_b: won[1], ...more });

test("a match that is on has the score of now and the time of it", () => {
  const card = match({ status: "IN_PROGRESS", winner_side: "", score_payload: innings });
  assert.equal(card.title, "Reds 64/3, Blues 61/8");
  assert.equal(card.page, "Reds vs Blues");
  assert.equal(card.text, "cards.scoreAt 4:12 pm · Tug · Juniors · Final · Mela");
  assert.deepEqual(card.picture.tag, LIVE);
  assert.deepEqual(board(card), ["Reds scoreBoard.overs 8.3 64/3", "Blues scoreBoard.overs 10.0 61/8"]);
  assert.deepEqual([card.picture.over, card.picture.versus, card.picture.end], ["Tug · Juniors · Final", "", "Ground A"]);
});

test("who has not batted yet has words and no number, and a chase says what is needed", () => {
  const first = match({ status: "IN_PROGRESS", winner_side: "", score_payload: { innings: innings.innings.slice(0, 1) } });
  assert.deepEqual([first.title, ...board(first)], ["Reds 64/3, Blues", "Reds scoreBoard.overs 8.3 64/3", "Blues scoreBoard.notBatted"]);
  const chase = match({ status: "IN_PROGRESS", winner_side: "", score_payload: { ...innings, live: { batting_side: "B", need_runs: 4, balls_left: 6 } } });
  assert.equal(chase.picture.end, "cards.need Blues 4 6");
  assert.ok(chase.text.startsWith("cards.need Blues 4 6 · cards.scoreAt"));
});

test("a game with sets shows each set, and the one that is played stands out", () => {
  const live = match({ status: "IN_PROGRESS", winner_side: "", score_payload: sets([[25, 22], [21, 25]], [1, 1], { rally_setup: {}, live: { set: 3, a: 12, b: 9 } }) });
  assert.equal(live.title, "Reds 1–1 Blues");
  assert.ok(live.text.startsWith("scoreBoard.setN 3: 12–9 · cards.scoreAt"));
  assert.deepEqual(board(live), ["Reds 25 21 12 1", "Blues 22 25 9 1"]);
  assert.deepEqual(live.picture.heads, ["scoreBoard.setN 1", "scoreBoard.setN 2", "scoreBoard.setN 3", "coverage.sets"]);
  assert.deepEqual([live.picture.running, live.picture.end], [true, "scoreBoard.playing 3"]);
  // In the first set the points are the score.
  const first = match({ status: "IN_PROGRESS", winner_side: "", score_payload: sets([], [0, 0], { rally_setup: {}, live: { set: 1, a: 4, b: 7 } }) });
  assert.deepEqual([first.title, ...board(first)], ["Reds 4–7 Blues", "Reds 4", "Blues 7"]);
  assert.deepEqual([first.picture.heads, first.picture.end], [[], "scoreBoard.playing 1"]);
  // Of seven sets the last five have room.
  const long = match({ winner_side: "B", score_payload: sets([[1, 9], [2, 9], [9, 3], [9, 4], [5, 9], [9, 6], [7, 9]], [3, 4]) });
  assert.deepEqual(board(long), ["Reds 9 9 5 9 7 3", "Blues 3 4 9 6 9 4"]);
  assert.equal(long.picture.heads?.[0], "scoreBoard.setN 3");
});

test("a match that is on without a score has its names and its place", () => {
  const card = match({ status: "IN_PROGRESS", winner_side: "", score_payload: null });
  assert.deepEqual([card.title, card.picture.versus, card.picture.end], ["Reds vs Blues", "vs", "Ground A"]);
  assert.ok(card.text.startsWith("eventHome.onNow · Tug"));
});

test("a match that comes has its day, time and place", () => {
  const card = match({ status: "SCHEDULED", winner_side: "", score_payload: null, scheduled_at: "2027-01-03T06:00:00Z" });
  assert.equal(card.title, "Reds vs Blues");
  assert.equal(card.text, "Sun, 3 January, 11:30 am · Ground A · Tug · Juniors · Final · Mela");
  assert.deepEqual([card.picture.tag, card.picture.versus, card.picture.end], [{ text: "cards.upcoming", tone: "plain" }, "vs", "Sun, 3 January, 11:30 am · Ground A"]);
  assert.equal(match({ status: "SCHEDULED", winner_side: "", scheduled_at: null, court_or_table: "" }).picture.end, "");
  assert.ok(match({ status: "SCHEDULED", scheduled_at: "2027-01-03T06:00:00Z" }, {}, { locale: "hi" }).picture.end?.startsWith("रवि, 3 जनवरी, सुबह 11:30 बजे"));
});

test("nothing is on or comes any more when the event is over", () => {
  const forgotten = match({ status: "IN_PROGRESS", winner_side: "", score_payload: innings }, {}, { over: true });
  assert.deepEqual([forgotten.title, forgotten.picture.tag], ["Reds vs Blues", undefined]);
  const never = match({ status: "SCHEDULED", winner_side: "", scheduled_at: "2027-01-03T06:00:00Z" }, {}, { over: true });
  assert.deepEqual([never.picture.tag, never.picture.end], [undefined, ""]);
});

test("a match that is over says who won, and the winner stands out", () => {
  const card = match({ winner_side: "B", score_payload: sets([[25, 20], [18, 25], [9, 15]], [1, 2]) });
  assert.equal(card.title, "rally.wonSets Blues 2 1");
  assert.equal(card.text, "coverage.against 20–25, 25–18, 15–9 Reds · Tug · Juniors · Final · Mela");
  assert.deepEqual(card.picture.tag, { text: "cards.result", tone: "win" });
  assert.deepEqual(card.picture.rows?.map((r) => [r.score, r.won, r.lost]), [["1", false, true], ["2", true, false]]);
  assert.equal(card.picture.end, "rally.wonSets Blues 2 1");
  // One set: its points are the score.
  assert.deepEqual(board(match({ score_payload: sets([[21, 13]], [1, 0]) })), ["Reds 21", "Blues 13"]);
  // Only the winner is known.
  const plain = match({ score_payload: null }, { words: "By a rope" }, { locale: "hi" });
  assert.deepEqual([plain.title, plain.text], ["findMatch.won लाल", "लाल vs Blues · By a rope · रस्सा · Juniors · Final · Mela"]);
  assert.equal(plain.picture.versus, "");
  const tie = match({ winner_side: "", is_draw: true, score_payload: { score_a: 2, score_b: 2 } });
  assert.deepEqual([tie.title, tie.text.split(" · ")[1], ...board(tie)], ["scorecard.result.tie", "2–2", "Reds 2", "Blues 2"]);
  assert.ok(match({ status: "WALKOVER", score_payload: null }).text.startsWith("Reds vs Blues · coverage.stopped"));
});

test("the journalist's photo of the end takes the place of the board", () => {
  const photo = { kind: "NEWS", id: "n1", key: "ab12" } as const;
  const { picture } = match({ score_payload: innings }, { photo });
  assert.deepEqual([picture.rows, picture.title, picture.photos], [undefined, "findMatch.won Reds", ["/api/v1/news/n1/photo/?v=ab12"]]);
  assert.deepEqual(picture.text, ["coverage.against 64/3 (8.3) – 61/8 (10.0) Blues"]);
});

test("a cancelled match has no score and no result", () => {
  const card = match({ status: "CANCELLED", winner_side: "", score_payload: innings });
  assert.deepEqual([card.title, card.text], ["Reds vs Blues", "events.matchStatus.CANCELLED · Tug · Juniors · Final · Mela"]);
  assert.deepEqual([card.picture.tag, card.picture.end, ...board(card)], [{ text: "events.matchStatus.CANCELLED", tone: "plain" }, "", "Reds", "Blues"]);
});

test("the message with a match says the same numbers", () => {
  assert.equal(scoreTitle(["Reds", "Blues"], null, say), "Reds vs Blues");
  assert.equal(scoreTitle(["Reds", "Blues"], { kind: "points", points: [18, 11] }, say), "Reds 18–11 Blues");
});

// ---- Photos and winners --------------------------------------------------------------------------

const link = (card: object, more: object = {}) => ({ card: { game: "Rangoli", game_hi: "रंगोली", group: "Women", group_hi: "", photos: [], ...card }, photo: null, rank: null, ...more }) as unknown as CoverageLink;
const who = (name: string, rank = 0) => ({ id: name, name, name_hi: `${name}-hi`, village: "Nayagaon", village_hi: "नयागाँव", rank });

test("one photo is about the person on it, whoever stands beside it on the page", () => {
  const photo = { kind: "ENTRY", id: "p1" };
  const card = photoCard(link({ photos: [who("Meena"), who("Asha")] }, { photo }), around());
  assert.deepEqual([card.title, card.text], ["Meena · Rangoli, Women", "Nayagaon · Mela"]);
  assert.deepEqual([card.picture.title, card.picture.over, card.picture.text, card.picture.whole], ["Meena", "Rangoli, Women", ["Nayagaon"], true]);
  assert.deepEqual([card.picture.tag, card.picture.photos], [{ text: "cards.participant", tone: "plain" }, ["/api/v1/entry-photos/p1/"]]);
  const first = photoCard(link({ photos: [who("Meena")] }, { photo, rank: 1 }), around({ locale: "hi" }));
  assert.deepEqual([first.picture.tag, first.text], [{ text: "cards.place 1", tone: "win" }, "cards.place 1 · नयागाँव · Mela"]);
});

test("winners are called by their names", () => {
  const winners = { places: [who("Meena", 1), who("Asha", 2), who("Ravi", 3)] };
  const card = winnersCard(link({ winners }, { photo: { kind: "NEWS", id: "n1" } }), around());
  assert.deepEqual([card.page, card.title], ["coverage.winners: Rangoli, Women", "cards.wins 1 Meena Rangoli, Women"]);
  assert.equal(card.text, "eventHome.placeName 2 Asha, eventHome.placeName 3 Ravi · Mela");
  assert.deepEqual([card.picture.over, card.picture.title], ["Women", "Rangoli"]);
  assert.deepEqual(card.picture.places?.map((p) => [p.rank, p.name, p.note]), [[1, "Meena", "Nayagaon"], [2, "Asha", "Nayagaon"], [3, "Ravi", "Nayagaon"]]);
  // Two share the first place, and the programme has one list only.
  const both = winnersCard(link({ group: "", winners: { places: [who("Meena", 1), who("Asha", 1)] } }), around());
  assert.deepEqual([both.title, both.text, both.picture.over, both.picture.title], ["cards.wins 2 coverage.two Meena Asha Rangoli", "Mela", "", "Rangoli"]);
});

// ---- One participant -----------------------------------------------------------------------------

const person = (more: Partial<PersonCard> = {}): PersonCard => ({ number: "P-7", name: "Meena Kumari", name_hi: "", village: "Nayagaon", village_hi: "", entries: [], on_now: false, next: null, photo: null, ...more });
const entry = (game: string, rank: number | null = null, group = "") => ({ game, game_hi: "", group, group_hi: "", team: "", team_hi: "", rank });

test("a participant has their programmes, and when it is their turn", () => {
  const next = { at: "2027-01-03T06:00:00Z", place: "Main stage", place_hi: "" };
  const card = personCard(person({ entries: [entry("Rangoli", null, "Women"), entry("Songs", null, "Women"), entry("Songs", null, "Pairs")], next }), around());
  assert.deepEqual([card.title, card.text], ["Meena Kumari", "Rangoli, Songs · Nayagaon · 3 January, 11:30 am, Main stage · Mela"]);
  assert.deepEqual([card.picture.tag, card.picture.over, card.picture.initial], [{ text: "cards.participant", tone: "plain" }, undefined, "M"]);
  assert.deepEqual(card.picture.text, ["Rangoli, Songs", "Nayagaon", "3 January, 11:30 am, Main stage"]);
  // With one programme only it stands above the name.
  const one = personCard(person({ entries: [entry("Rangoli", null, "Women")] }), around());
  assert.deepEqual([one.picture.over, one.picture.text], ["Rangoli, Women", ["Nayagaon"]]);
  assert.deepEqual(personCard(person({ entries: [entry("Rangoli")], next }), around({ over: true })).picture.text, ["Nayagaon"]);
});

test("the best place of a participant is their tag", () => {
  const card = personCard(person({ entries: [entry("Songs", 3, "Women"), entry("Rangoli", 1, "Women"), entry("Chess"), entry("Rangoli", null, "Pairs")], on_now: true, photo: { kind: "ENTRY", id: "p1", key: "" } }), around());
  assert.deepEqual([card.picture.tag, card.picture.over, card.picture.text], [{ text: "cards.place 1", tone: "win" }, "Rangoli, Women", ["Songs, Chess", "Nayagaon"]]);
  assert.equal(card.text, "cards.place 1 · Rangoli, Women · Songs, Chess · Nayagaon · Mela");
  assert.deepEqual(personCard(person({ entries: [entry("Songs")], on_now: true }), around()).picture.tag, LIVE);
  assert.equal(personCard(person({ name: "श्रीमती मीना" }), around()).picture.initial, "श्री");
});

// ---- One programme -------------------------------------------------------------------------------

const programme = (more: Partial<ProgrammeCard> = {}): ProgrammeCard => ({ game: "Rangoli", game_hi: "रंगोली", about: "Two hours.", about_hi: "", entries: 34, on_now: false, on_stage: "", on_stage_hi: "", next: null, winners: [], photos: [], ...more });

test("a programme says when it is, then who is on the stage, and then who won", () => {
  const next = { at: "2027-01-03T06:00:00Z", place: "Main hall", place_hi: "" };
  const before = programmeCard(programme({ next }), around());
  assert.deepEqual([before.title, before.text], ["Rangoli", "3 January, 11:30 am, Main hall · Two hours. · cards.entries 34 · Mela"]);
  assert.deepEqual([before.picture.tag, before.picture.text], [{ text: "3 January, 11:30 am", tone: "plain" }, ["Main hall", "Two hours.", "cards.entries 34"]]);

  const stage = programmeCard(programme({ next, on_now: true, on_stage: "Meena" }), around());
  assert.deepEqual([stage.picture.tag, stage.picture.text], [{ text: "cards.onStage", tone: "live" }, ["Meena", "Two hours.", "cards.entries 34"]]);
  assert.ok(stage.text.startsWith("cards.onStage: Meena · Two hours."));
  assert.deepEqual(programmeCard(programme({ on_now: true }), around()).picture.tag, LIVE);

  const winners = [{ rank: 1, name: "Meena", name_hi: "", group: "Women", group_hi: "" }, { rank: 1, name: "Ravi", name_hi: "", group: "", group_hi: "" }];
  const after = programmeCard(programme({ winners, photos: [{ kind: "NEWS", id: "n1", key: "" }, { kind: "ENTRY", id: "p1", key: "" }] }), around({ over: true }));
  assert.deepEqual([after.picture.tag, after.picture.text, after.picture.places?.length], [{ text: "coverage.winners", tone: "win" }, [], 2]);
  assert.ok(after.text.startsWith("eventHome.placeName 1 Meena (Women), eventHome.placeName 1 Ravi · Two hours."));
  assert.deepEqual(after.picture.photos, ["/api/v1/news/n1/photo/", "/api/v1/entry-photos/p1/"]);
  const one = programmeCard(programme({ winners: [1, 2].map((rank) => ({ rank, name: `N${rank}`, name_hi: "", group: "Women", group_hi: "" })) }), around());
  assert.deepEqual([one.picture.over, one.picture.places], ["Women", [{ rank: 1, name: "N1" }, { rank: 2, name: "N2" }]]);
  // While there are winners already and more comes, the next time counts.
  assert.deepEqual(programmeCard(programme({ winners, next }), around()).picture.places, []);
  assert.equal(programmeCard(programme({ about: "", entries: 0 }), around()).text, "Mela");
});

// ---- The event -----------------------------------------------------------------------------------

const item = (more: Partial<LiveItem>): LiveItem =>
  ({ kind: "match", id: "m", module_name: "Tug", module_name_hi: "", category_name: "Juniors", category_name_hi: "", round_label: "", round_label_hi: "", side_a_name: "Reds", side_a_name_hi: "", side_b_name: "Blues", side_b_name_hi: "", stale: false, score_payload: null, performer_name: "", ...more }) as LiveItem;
const feed = (...live: LiveItem[]) => ({ live }) as LiveFeed;
const points = (a: number, b: number) => ({ score_a: a, score_b: b });

test("the link to the event has the scores of all matches that are on", () => {
  const card = liveCard(feed(item({}), item({ module_name: "Chess", score_payload: points(1, 0) }), item({ module_name: "Carrom", score_payload: points(18, 11) }), item({ stale: true })), around());
  assert.equal(card?.title, "Mela");
  // Those with a score come first.
  assert.equal(card?.text, "Chess: Reds 1–0 Blues · Carrom: Reds 18–11 Blues · Tug: Reds vs Blues · cards.scoreAt 4:12 pm");
  assert.deepEqual(card?.picture.matches?.map((m) => [m.over, ...m.rows.map((r) => r.score)]), [["Chess · Juniors", "1", "0"], ["Carrom · Juniors", "18", "11"], ["Tug · Juniors", "", ""]]);
  assert.deepEqual([card?.picture.tag, card?.picture.more], [LIVE, ""]);
  const five = liveCard(feed(item({}), item({}), item({}), item({}), item({ kind: "performance" as LiveItem["kind"], performer_name: "Meena" })), around());
  assert.deepEqual([five?.picture.matches?.length, five?.picture.more], [3, "cards.more 2"]);
});

test("one match gets the whole board, and a performance its name", () => {
  const singer = item({ kind: "performance" as LiveItem["kind"], module_name: "Songs", category_name: "Girls", performer_name: "Meena" });
  const both = liveCard(feed(singer, item({ score_payload: innings })), around());
  assert.deepEqual([both?.picture.matches, both && board(both)], [undefined, ["Reds scoreBoard.overs 8.3 64/3", "Blues scoreBoard.overs 10.0 61/8"]]);
  assert.equal(both?.picture.end, "cards.onStage: Meena");
  const alone = liveCard(feed(singer), around());
  assert.deepEqual([alone?.picture.over, alone?.picture.title, alone?.picture.text, alone?.text], ["Songs, Girls", "Meena", ["cards.onStage"], "cards.onStage: Meena"]);
  for (const nothing of [null, feed(), feed(item({ stale: true }))]) assert.equal(liveCard(nothing, around()), null);
  assert.equal(liveCard(feed(item({})), around({ over: true })), null);
});

test("at other times the link to the event has its days, its place and its picture", () => {
  const event = { start_date: "2027-01-02", end_date: "2027-01-03", venue: "School ground", description: "Games and songs." } as FestivalList;
  const host = { en: "The hosts", hi: "मेज़बान", picture: "/media/host.png", own: true };
  const card = eventCard(event, host, "/media/cover.jpg", around());
  assert.deepEqual([card.title, card.text], ["Mela", "2–3 January 2027 · School ground · The hosts · Games and songs."]);
  const { picture } = card;
  assert.deepEqual([picture.event, picture.logo, picture.title, picture.text], ["The hosts", "/media/host.png", "Mela", ["School ground", "Games and songs."]]);
  assert.deepEqual([picture.tag, picture.photos], [{ text: "2–3 January 2027", tone: "plain" }, ["/media/cover.jpg"]]);
  const long = eventCard({ ...event, start_date: "2026-12-31" }, host, null, around());
  assert.deepEqual([long.picture.tag?.text, long.picture.photos], ["31 Dec 2026 – 3 Jan 2027", []]);
});
