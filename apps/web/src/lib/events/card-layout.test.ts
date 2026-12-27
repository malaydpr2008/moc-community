import assert from "node:assert/strict";
import { test } from "node:test";

import { type CardRow, type Drawing, drawable, type Face, FACES, HEIGHT, layout, readable, type ShareCard, WIDTH, wordsOf } from "./card-layout.ts";

/** Every letter is equally wide here, and a space half as wide. */
const LETTER = 58;
const widthOf = (_: Face, word: string) => (word === " " ? LETTER / 2 : word.length * LETTER);

interface Line {
  text: string;
  size: number;
  /** From where to where, and its base. */
  from: number;
  to: number;
  base: number;
}

const linesOf = ({ svg }: Drawing): Line[] =>
  [...svg.matchAll(/<text x="(-?\d+)" y="(-?\d+)" font-family="([^"]+)" font-size="([\d.]+)"([^>]*)>([^<]*)<\/text>/g)].map((m) => {
    const [x, base, size] = [Number(m[1]), Number(m[2]), Number(m[4])];
    const text = (m[6] ?? "").replace(/&lt;/g, "<").replace(/&gt;/g, ">").replace(/&amp;/g, "&");
    const wide = ([...text].reduce((n, c) => n + (c === " " ? LETTER / 2 : LETTER), 0) * size) / 100;
    const anchor = /text-anchor="(\w+)"/.exec(m[5] ?? "")?.[1];
    const from = anchor === "end" ? x - wide : anchor === "middle" ? x - wide / 2 : x;
    return { text, size, base, from, to: from + wide };
  });
const textsOf = (drawing: Drawing) => linesOf(drawing).map((l) => l.text);

const card = (more: Partial<ShareCard>): ShareCard => ({ event: "Mela", logo: "/logo.png", foot: ["Our site", "What it is"], ...more });
const draw = (more: Partial<ShareCard>, ratios: number[] = []) => layout(readable(card(more)), ratios, widthOf);

/** Nothing leaves the picture, and no line stands on another one. */
function tidy(drawing: Drawing, name: string): void {
  const lines = linesOf(drawing);
  assert.ok(lines.length > 1, name);
  for (const l of lines) {
    assert.ok(l.from >= 40 && l.to <= WIDTH - 20, `${name}: "${l.text}" from ${Math.round(l.from)} to ${Math.round(l.to)}`);
    assert.ok(l.base - l.size * 0.7 >= 20 && l.base <= HEIGHT - 20, `${name}: "${l.text}" at ${l.base}`);
    assert.ok(l.size >= 28, `${name}: "${l.text}" is only ${l.size} large`);
  }
  for (const [i, a] of lines.entries()) {
    for (const b of lines.slice(i + 1)) {
      const beside = a.to <= b.from || b.to <= a.from;
      const above = a.base <= b.base - b.size * 0.7 || b.base <= a.base - a.size * 0.7;
      assert.ok(beside || above, `${name}: "${a.text}" and "${b.text}"`);
    }
  }
}

const LONG = "Mahendrasinghrajendra Chandrawatrathore and Lakshmikumari Annapurnavaishnav of Nayagaon";
const LONG_HI = "श्रीमती महेन्द्रसिंह चन्द्रावत एवं लक्ष्मीकुमारी राठौड़ नयागाँव वाले परिवार की ओर से";
const row = (name: string, more: Partial<CardRow> = {}): CardRow => ({ name, ...more });

// ---- Letters -------------------------------------------------------------------------------------

test("letters that the fonts lack are left out, and the others stay whole", () => {
  assert.equal(drawable("🏆 Avani wins 🎉🎉  the cup"), "Avani wins the cup");
  assert.equal(drawable("Hemant's 21-19 — “close” ₹ 5…"), "Hemant’s 21-19 — “close” ₹ 5…");
  assert.equal(drawable("a‑b −3\n\nnext"), "a-b -3 next");
  // A joiner belongs between Hindi letters; the one of an emoji goes with it.
  assert.equal(drawable("क्‍ष 👩‍👩‍👧 श्री"), "क्‍ष श्री");
  assert.equal(drawable("ગુજરાતી"), "");
  assert.equal(drawable(null), "");
});

test("every text of a card is cleaned, and addresses are not touched", () => {
  const clean = readable(card({ title: "Won 🏆", rows: [row("A 😀"), row("B")], photos: ["/a’b.jpg"], places: [{ rank: 1, name: "C 🎉" }] }));
  assert.deepEqual([clean.title, clean.rows?.[0].name, clean.places, clean.photos, clean.logo], ["Won", "A", [{ rank: 1, name: "C" }], ["/a’b.jpg"], "/logo.png"]);
  assert.deepEqual(clean.foot, ["Our site", "What it is"]);
});

test("letters with a meaning of their own in a drawing are written safely", () => {
  assert.ok(draw({ title: "<b> & Co" }).svg.includes("&lt;b&gt; &amp; Co"));
});

test("every word that is drawn was measured before", () => {
  const all = card({
    title: "one two", over: "three", text: ["four"], end: "five", versus: "vs", more: "six", heads: ["seven"], tag: { text: "eight", tone: "live" },
    rows: [row("nine", { score: "10", cells: ["eleven"] }), row("twelve")], places: [{ rank: 3, name: "thirteen", note: "fourteen" }],
  });
  const words = new Set(wordsOf(all));
  for (const word of "one two three four five vs six seven eight nine 10 eleven twelve thirteen fourteen 3 Mela Our site What it is … · –".split(" ")) assert.ok(words.has(word), word);
});

// ---- Looks ---------------------------------------------------------------------------------------

test("a photo stands whole at the right, and no word is written over it", () => {
  for (const ratio of [0.5, 0.75, 1, 1.33, 1.78, 2.4]) {
    const drawing = draw({ title: LONG, text: [LONG], over: "Badminton", tag: { text: "Winner", tone: "win" } }, [ratio]);
    tidy(drawing, `ratio ${ratio}`);
    const [photo] = drawing.photos;
    assert.ok(photo && photo.x + photo.width === WIDTH && photo.height === HEIGHT, `ratio ${ratio}`);
    // The first part of the photo goes over into the colours behind the words.
    for (const l of linesOf(drawing)) assert.ok(l.to <= photo.x + (photo.fade ?? 0) / 2, `ratio ${ratio}: ${l.text}`);
    assert.equal(drawing.back, "blurred");
  }
  // One that somebody picked keeps more of its width, and a very wide one fills the picture.
  const width = (whole: boolean) => draw({ title: "Asha", whole }, [1.33]).photos[0]?.width ?? 0;
  assert.ok(width(true) > width(false));
  const wide = draw({ title: LONG, over: "Dance", whole: true }, [1.78]);
  assert.deepEqual([wide.back, wide.photos[0]?.width], ["photo", WIDTH]);
  tidy(wide, "wide");
  assert.ok(linesOf(wide).every((l) => l.base < 120 || l.base > 330));
});

test("two or three photos share the right side without covering each other", () => {
  for (const ratios of [[1, 1], [1, 2, 0.5], [1, 1, 1, 1, 1]]) {
    const drawing = draw({ title: "Rangoli", text: [LONG, "34 entries"] }, ratios);
    tidy(drawing, `${ratios.length} photos`);
    const { photos } = drawing;
    assert.equal(photos.length, Math.min(3, ratios.length));
    for (const [i, a] of photos.entries()) {
      assert.ok(a.x + a.width <= WIDTH && a.y + a.height <= HEIGHT);
      for (const b of photos.slice(i + 1)) assert.ok(a.x + a.width <= b.x || b.x + b.width <= a.x || a.y + a.height <= b.y || b.y + b.height <= a.y);
    }
  }
});

test("long names stay inside, in both languages", () => {
  const live = { text: "LIVE 11:59 am", tone: "live" } as const;
  for (const long of [LONG, LONG_HI]) {
    for (const ratios of [[], [0.75], [1.5], [1, 1, 1]]) {
      const many = Array.from({ length: 6 }, (_, i) => ({ rank: i + 1, name: long, note: "Nayagaon" }));
      tidy(draw({ event: long, title: long, text: [long, "Nayagaon", long], over: long, tag: live }, ratios), `words, ${ratios.length} photos`);
      tidy(draw({ event: long, title: "Women singles", over: "Carrom", places: many, tag: live }, ratios), `places, ${ratios.length} photos`);
    }
    const sets = ["25", "21", "12", "25", "15"];
    const heads = ["Set 1", "Set 2", "Set 3", "Set 4", "Set 5", "Sets"];
    const two = [row(long, { score: "3", cells: sets, won: true }), row(long, { score: "2", cells: sets, lost: true })] as [CardRow, CardRow];
    tidy(draw({ event: long, over: long, rows: two, heads, end: long, tag: live }), "five sets");
    tidy(draw({ event: long, over: long, rows: [row(long, { score: "164/3", cells: ["18.3 overs"] }), row(long, { cells: ["not batted yet"] })], tag: live }), "innings");
    tidy(draw({ over: "Final", rows: [row(long), row(long)], versus: "vs", end: long }), "upcoming");
    for (const count of [2, 3, 5]) {
      const matches = Array.from({ length: count }, () => ({ over: long, rows: [row(long, { score: "164/3" }), row(long, { score: "161/10" })] as [CardRow, CardRow] }));
      tidy(draw({ event: long, matches, more: "+ 4 more", tag: live }), `${count} matches`);
    }
  }
});

test("a short name is larger than a long one, and a cut one says so", () => {
  const size = (title: string) => Math.max(...linesOf(draw({ title }, [1])).filter((l) => !["Mela", "Our site"].includes(l.text)).map((l) => l.size));
  assert.ok(size("Asha") > size(LONG));
  assert.ok(textsOf(draw({ title: `${LONG} ${LONG} ${LONG}` }, [1])).some((text) => text.endsWith("…")));
  // One endless word is cut between two letters as people count them.
  const word = textsOf(draw({ title: "श्री".repeat(40) }, [1])).find((text) => text.startsWith("श्री"));
  assert.match(word ?? "", /^(श्री)+…$/);
});

test("each part has its own line where there is room, and no line begins or ends with a dot", () => {
  const parts = ["Rangoli, Songs", "Nayagaon", "3 January, 11:30 am, Main stage"];
  const shown = (text: string[], ratios: number[] = []) => textsOf(draw({ title: "Asha", text }, ratios)).filter((l) => !["Mela", "Asha", "Our site", "Our site · What it is"].includes(l));
  assert.deepEqual(shown(parts), parts);
  for (const ratios of [[], [0.7], [1.4]]) {
    const many = shown([LONG, "Nayagaon", "3 January, 11:30 am, Main stage", "34 entries"], ratios);
    assert.ok(many.length > 1);
    for (const line of many) assert.ok(!/^·|·…?$|(^| )\d+$|^(am|entries|January)/.test(line), line);
  }
  // One after the other they need less room.
  const short = shown(["Asha", "Ravi", "Meena", "Kavita", "34 entries"]);
  assert.ok(short.length < 5 && short.some((line) => line.includes("Asha · Ravi")), short.join("|"));
});

test("the group of a winner stands beside the name, if need be a smaller one", () => {
  const places = [{ rank: 1, name: "Meena Kumari", note: "Women" }, { rank: 1, name: LONG, note: "Children" }];
  for (const ratios of [[], [1]]) {
    const lines = linesOf(draw({ title: "Rangoli", places }, ratios));
    const [name, note] = ["Meena Kumari", "Women"].map((text) => lines.find((l) => l.text === text));
    assert.ok(name && note && note.from > name.to && Math.abs(note.base - name.base) < 12, `${ratios.length} photos`);
    // Where only the name has room it is not cut for the sake of the group.
    assert.ok(!lines.some((l) => l.text === "Children"));
  }
});

test("each number stands on the line of its own side, and the last set stands out while it is played", () => {
  const rows = [row("Reds", { score: "1", cells: ["25", "12"] }), row("Blues", { score: "0", cells: ["22", "9"] })] as [CardRow, CardRow];
  const drawing = draw({ over: "Final", rows, heads: ["Set 1", "Set 2", "Sets"], running: true });
  const at = (text: string) => linesOf(drawing).find((l) => l.text === text);
  for (const [name, ...numbers] of [["Reds", "25", "12", "1"], ["Blues", "22", "9", "0"]] as const) {
    for (const n of numbers) assert.ok(Math.abs((at(n)?.base ?? 0) - (at(name)?.base ?? 0)) < 20, `${name} ${n}`);
  }
  // Every number stands below the name of its set.
  for (const [head, a, b] of [["Set 1", "25", "22"], ["Set 2", "12", "9"], ["Sets", "1", "0"]] as const) assert.deepEqual([at(a)?.to, at(b)?.to].map((x) => Math.round(x ?? 0)), [Math.round(at(head)?.to ?? 0), Math.round(at(head)?.to ?? 0)]);
  const gold = (text: string) => new RegExp(`fill="#fbbf24"[^>]*>${text}<`).test(drawing.svg);
  assert.deepEqual([gold("12"), gold("9"), gold("25")], [true, true, false]);
});

test("without a photo a person has their letter, and other cards a flower", () => {
  assert.ok(textsOf(draw({ title: "Asha", initial: "A" })).includes("A"));
  assert.ok(!textsOf(draw({ title: "Asha", initial: "A" }, [1])).includes("A"));
  assert.equal(draw({ title: "Asha" }).back, "warm");
  assert.match(draw({ title: "Asha" }).svg, /<path d="M0 /);
});

test("no logo leaves no empty place, and what the site is comes only where it has room", () => {
  const x = (more: Partial<ShareCard>) => linesOf(draw({ title: "Asha", ...more })).find((l) => l.text === "Mela")?.from;
  assert.ok((x({ logo: null }) ?? 0) < (x({}) ?? 0));
  assert.equal(draw({ logo: null, title: "Asha" }).logo, null);
  assert.ok(textsOf(draw({ title: "Asha" })).includes("Our site · What it is"));
  assert.ok(textsOf(draw({ title: "Asha", foot: ["Our site", "What it is and what it does"] }, [1])).includes("Our site"));
  assert.ok(FACES.head && FACES.text);
});
