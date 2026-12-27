/**
 * Spec 078: the picture of a link, as WhatsApp shows it above the title. Where everything stands, in the look of the site.
 * On a phone it is about a quarter as large, so nothing that must be read is smaller than 34. Pure: tested in plain Node;
 * `site/card-picture.ts` measures the words before and draws the result.
 */
export const WIDTH = 1200;
export const HEIGHT = 630;

export type Face = "head" | "text";
/** The width of a word at size 100. */
export type WidthOf = (face: Face, word: string) => number;
export type Tone = "live" | "win" | "plain";

export interface CardRow {
  name: string;
  /** Before the score, smaller: overs, sets that are won, or the points of each set. */
  cells?: string[];
  score?: string;
  /** Who won stands out, and who lost steps back. */
  won?: boolean;
  lost?: boolean;
}

export interface CardPlace {
  rank: number;
  name: string;
  note?: string;
}

/** What a card says. Everything is ready to be read; what is empty is left out. */
export interface ShareCard {
  /** On top: the event, and the logo of its organization. */
  event: string;
  logo?: string | null;
  tag?: { text: string; tone: Tone };
  /** The game or the programme, above the title. */
  over?: string;
  title?: string;
  /** Each part on a line of its own where there is room for that. */
  text?: string[];
  /** The first one is the most important. */
  photos?: string[];
  /** The card is about this photo, so it is cut as little as possible. */
  whole?: boolean;
  /** The two sides of one match, and the word between them while there is no score. */
  rows?: [CardRow, CardRow];
  heads?: string[];
  versus?: string;
  /** The last set is being played, so its points stand out. */
  running?: boolean;
  /** Several matches that are on, and how many more there are. */
  matches?: { over: string; rows: [CardRow, CardRow] }[];
  more?: string;
  places?: CardPlace[];
  /** The result, or the time and the place. */
  end?: string;
  /** A large letter where a person has no photo. */
  initial?: string;
  /** Small at the bottom: the name of the website, and what it is where there is room. */
  foot: [name: string, what?: string];
}

export interface Area {
  x: number;
  y: number;
  width: number;
  height: number;
  radius?: number;
  /** Over so much of its left side a photo goes over into the colours behind it. */
  fade?: number;
}

export interface Drawing {
  back: "dark" | "warm" | "photo" | "blurred";
  /** Where each photo stands, in the order of the card. With "photo" the first one fills the picture. */
  photos: Area[];
  logo: Area | null;
  /** Above the photos: shades, words and marks. */
  svg: string;
}

export const FACES: Record<Face, string> = { head: "Card Head, Card Head Hindi", text: "Card Text, Card Text Hindi" };

const INK = "#1c1917";
const WHITE = "#ffffff";
const SOFT = "#e7dcd4";
const WARM = "#fdba74";
const GOLD = "#fbbf24";
const CREAM = "#fff3e8";
const RED = "#dc2626";
const BRAND = "#8f2c07";

const PAD = 56;
const FOOT = 594;
const SPACE = " ";
const CUT = "…";
const DOT = "·";
const DASH = "–";
const APART = ` ${DOT} `;

// ---- Words -----------------------------------------------------------------------------------

const HINDI = /[\u0900-\u097F]/;
/** What the four font files have. Anything else, such as an emoji, would be an empty box; it stays in the message itself. */
const KNOWN = /[^\u0020-\u007E\u00A1-\u00AC\u00AE-\u00FF\u0152\u0153\u0900-\u097F\u200C\u200D\u2013\u2014\u2018-\u201A\u201C-\u201E\u2022\u2026\u20AC\u20B9]/gu;

export function drawable(text: string | null | undefined): string {
  return (text ?? "")
    .replace(/[\u2010-\u2012\u2212]/g, "-")
    .replace(/(?<=[\p{L}\d])'(?=\p{L})/gu, "\u2019")
    .replace(/\s+/g, SPACE)
    .replace(KNOWN, "")
    // The joiners belong between Hindi letters; after an emoji they are left over.
    .replace(/(?<![\u0900-\u097F])[\u200C\u200D]+/g, "")
    .replace(/ {2,}/g, SPACE)
    .trim();
}

/** The card with only such letters as the fonts have. */
export function readable(card: ShareCard): ShareCard {
  const clean = (value: unknown): unknown => {
    if (typeof value === "string") return drawable(value);
    if (Array.isArray(value)) return value.map(clean);
    return value && typeof value === "object" ? Object.fromEntries(Object.entries(value).map(([k, v]) => [k, clean(v)])) : value;
  };
  const { logo, photos, ...words } = card;
  return { ...(clean(words) as Omit<ShareCard, "logo" | "photos">), logo, photos };
}

/** "11:30 am", "3 January" and a dot with the word before it are not taken apart. */
const TOGETHER = / (?=·|(?:am|pm|बजे)(?!\p{L}))|(?<=(?:^| )\d{1,2}) (?=\p{L})/gu;
const JOINT = "\u00A0";
/** Between two lines nothing else has to keep two things apart. */
const bare = (line: string) => line.replace(/ ·$/, "");

const escape = (text: string) => text.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");

/** How far a line reaches above its base, and how far the next one is. Hindi has signs above and below its letters. */
const rise = (text: string) => (HINDI.test(text) ? 0.86 : 0.74);
const step = (text: string) => (HINDI.test(text) ? 1.34 : 1.2);

/** Every word that a card can need, for measuring. */
export function wordsOf(card: ShareCard): string[] {
  const rows = [...(card.rows ?? []), ...(card.matches ?? []).flatMap((m) => m.rows)];
  const texts = [
    card.event,
    card.tag?.text,
    card.over,
    card.title,
    ...(card.text ?? []),
    card.end,
    card.versus,
    card.more,
    ...card.foot,
    DOT,
    DASH,
    ...(card.heads ?? []),
    ...rows.flatMap((r) => [r.name, r.score, ...(r.cells ?? [])]),
    ...(card.matches ?? []).map((m) => m.over),
    ...(card.places ?? []).flatMap((p) => [p.name, p.note, String(p.rank)]),
  ];
  return [...new Set([SPACE, CUT, ...texts.flatMap((t) => (t ?? "").split(SPACE))])].filter(Boolean);
}

interface Block {
  lines: string[];
  size: number;
  face: Face;
  /** Not everything is there. */
  cut?: boolean;
}

class Words {
  private widthOf: WidthOf;
  constructor(widthOf: WidthOf) {
    this.widthOf = widthOf;
  }

  width(face: Face, text: string, size: number): number {
    const words = text.split(SPACE);
    const sum = words.reduce((n, w) => n + this.widthOf(face, w), 0);
    return ((sum + (words.length - 1) * this.widthOf(face, SPACE)) * size) / 100;
  }

  /** The words in lines, as many as it takes. */
  private wrap(face: Face, text: string, size: number, width: number): string[] {
    const lines: string[] = [];
    let line = "";
    for (const together of text.replace(TOGETHER, JOINT).split(SPACE).filter(Boolean)) {
      const word = together.replaceAll(JOINT, SPACE);
      const longer = line ? line + SPACE + word : word;
      if (line && this.width(face, bare(longer), size) > width) {
        lines.push(line);
        line = word;
      } else line = longer;
    }
    return line ? [...lines, line] : lines;
  }

  private fits(face: Face, lines: string[], size: number, width: number): boolean {
    return lines.every((line) => this.width(face, bare(line), size) <= width);
  }

  /** The line, or as much of it as there is room for. */
  short(face: Face, text: string, size: number, width: number): string {
    if (this.width(face, text, size) <= width) return text;
    const words = text.split(SPACE);
    while (words.length > 1) {
      words.pop();
      const cut = words.join(SPACE).replace(/[\s,;:.·–—-]+$/, "") + CUT;
      if (this.cutWidth(face, cut, size) <= width) return cut;
    }
    const letters = lettersOf(words[0] ?? "");
    const room = (width - this.width(face, CUT, size)) / Math.max(1, this.width(face, words[0] ?? "", size));
    return letters.slice(0, Math.max(1, Math.floor(letters.length * room) - 1)).join("") + CUT;
  }

  private cutWidth(face: Face, text: string, size: number): number {
    return this.width(face, text.slice(0, -1), size) + this.width(face, CUT, size);
  }

  /** The largest size in which the whole text fits, else the smallest one with the end cut off. */
  fit(face: Face, text: string, width: number, sizes: readonly number[], most: number | ((size: number) => number)): Block {
    const max = (size: number) => Math.max(1, typeof most === "number" ? most : most(size));
    for (const size of sizes) {
      const lines = this.wrap(face, text, size, width);
      if (lines.length <= max(size) && this.fits(face, lines, size, width)) return { lines: this.even(face, text, size, width, lines).map(bare), size, face };
    }
    const size = sizes[sizes.length - 1] ?? 34;
    const lines = this.wrap(face, text, size, width);
    const shown = lines.slice(0, max(size));
    if (lines.length > shown.length) shown[shown.length - 1] += SPACE + lines.slice(shown.length).join(SPACE);
    const said = shown.map((line) => this.short(face, bare(line), size, width));
    return { lines: said, size, face, cut: said.some((line, i) => line !== bare(shown[i] ?? "")) };
  }

  /** Each part on lines of its own, or else one after the other with a dot between them. */
  parts(face: Face, texts: readonly string[], width: number, sizes: readonly number[], most: (size: number) => number): Block {
    for (const size of sizes) {
      const lines = texts.flatMap((text) => this.even(face, text, size, width, this.wrap(face, text, size, width)));
      if (lines.length <= most(size) && this.fits(face, lines, size, width)) return { lines: lines.map(bare), size, face };
    }
    return this.fit(face, texts.join(APART), width, sizes, most);
  }

  /** On one line, or else on two in a smaller size. */
  one(face: Face, text: string, width: number, sizes: readonly number[], smaller: readonly number[]): Block {
    const whole = this.fit(face, text, width, sizes, 1);
    return whole.cut ? this.fit(face, text, width, smaller, 2) : whole;
  }

  /** The same number of lines, about equally long: no single word is left over in the last one. */
  private even(face: Face, text: string, size: number, width: number, lines: string[]): string[] {
    if (lines.length < 2) return lines;
    let best = lines;
    for (let narrow = width * 0.95; narrow > width / 2; narrow -= width * 0.05) {
      const tried = this.wrap(face, text, size, narrow);
      if (tried.length > lines.length || !this.fits(face, tried, size, narrow)) break;
      best = tried;
    }
    return best;
  }
}

/** Letters as people count them: "श्री" is one, not four. */
const lettersOf = (text: string) => Array.from(new Intl.Segmenter("hi", { granularity: "grapheme" }).segment(text), (s) => s.segment);

// ---- Marks -----------------------------------------------------------------------------------

type Style = { fill?: string; anchor?: "start" | "middle" | "end"; opacity?: number };

function line(x: number, y: number, size: number, face: Face, text: string, { fill = WHITE, anchor = "start", opacity = 1 }: Style = {}): string {
  const more = `${anchor === "start" ? "" : ` text-anchor="${anchor}"`}${opacity === 1 ? "" : ` fill-opacity="${opacity}"`}`;
  return `<text x="${Math.round(x)}" y="${Math.round(y)}" font-family="${FACES[face]}" font-size="${size}" fill="${fill}"${more}>${escape(text)}</text>`;
}

const heightOf = (b: Block) => {
  const first = b.lines[0] ?? "";
  const last = b.lines[b.lines.length - 1] ?? "";
  const between = b.lines.slice(1).reduce((n, l) => n + step(l) * b.size, 0);
  return rise(first) * b.size + between + (HINDI.test(last) ? 0.34 : 0.2) * b.size;
};

/** A block of lines with its upper edge at `y`. */
function block(x: number, y: number, b: Block, style: Style = {}): string {
  let base = y + rise(b.lines[0] ?? "") * b.size;
  return b.lines
    .map((text, i) => {
      if (i) base += step(text) * b.size;
      return line(x, base, b.size, b.face, text, style);
    })
    .join("");
}

/** One or two lines with their middle at `y`. */
function middle(x: number, y: number, b: Block, style: Style = {}): string {
  const hindi = HINDI.test(b.lines.join(""));
  const between = step(b.lines.join("")) * b.size;
  const base = y + b.size * (hindi ? 0.3 : 0.355) - ((b.lines.length - 1) * between) / 2;
  return b.lines.map((text, i) => line(x, base + i * between, b.size, b.face, text, style)).join("");
}

const box = (a: Area, fill: string, more = "") =>
  `<rect x="${Math.round(a.x)}" y="${Math.round(a.y)}" width="${Math.round(a.width)}" height="${Math.round(a.height)}" rx="${a.radius ?? 0}" fill="${fill}"${more}/>`;

const TAG = 60;
const TAG_SIZE = 34;
const TONES: Record<Tone, { back: string; ink: string }> = {
  live: { back: RED, ink: WHITE },
  win: { back: GOLD, ink: INK },
  plain: { back: CREAM, ink: BRAND },
};

function tagWidth(words: Words, tag: NonNullable<ShareCard["tag"]>): number {
  return Math.round(words.width("head", tag.text, TAG_SIZE) + 48 + (tag.tone === "live" ? 32 : 0));
}

function drawTag(words: Words, tag: NonNullable<ShareCard["tag"]>, x: number, y: number): string {
  const { back, ink } = TONES[tag.tone];
  const dot = tag.tone === "live" ? 32 : 0;
  return (
    box({ x, y, width: tagWidth(words, tag), height: TAG, radius: TAG / 2 }, back) +
    (dot ? `<circle cx="${Math.round(x + 34)}" cy="${y + TAG / 2}" r="9" fill="${WHITE}"/>` : "") +
    line(x + 24 + dot, y + TAG / 2 + TAG_SIZE * (HINDI.test(tag.text) ? 0.3 : 0.36), TAG_SIZE, "head", tag.text, { fill: ink })
  );
}

/** A quiet flower of coloured powder, as it is laid in front of a house, where there is no photo. */
function flower(x: number, y: number, r: number, strong = 1): string {
  const petals = (count: number, from: number, to: number, wide: number, turn = 0) => {
    const [a, b, w] = [from * r, to * r, wide * r].map(Math.round) as [number, number, number];
    const long = b - a;
    const d = `M0 ${-a}C${w} ${-Math.round(a + long * 0.35)} ${Math.round(w * 0.8)} ${-Math.round(a + long * 0.72)} 0 ${-b}C${-Math.round(w * 0.8)} ${-Math.round(a + long * 0.72)} ${-w} ${-Math.round(a + long * 0.35)} 0 ${-a}Z`;
    return Array.from({ length: count }, (_, i) => `<path d="${d}" transform="rotate(${(360 / count) * i + turn})"/>`).join("");
  };
  const dots = Array.from({ length: 16 }, (_, i) => `<circle cy="${-Math.round(r * 1.08)}" r="${Math.round(r * 0.022)}" transform="rotate(${22.5 * i + 11.25})"/>`).join("");
  return `<g transform="translate(${x} ${y})" fill="${WARM}" fill-opacity="${0.09 * strong}" stroke="${WARM}" stroke-opacity="${0.34 * strong}" stroke-width="3">${petals(16, 0.5, 1, 0.15)}${petals(16, 0.42, 0.78, 0.09, 11.25)}${petals(8, 0.14, 0.52, 0.17)}${petals(8, 0.12, 0.36, 0.07, 22.5)}<circle r="${Math.round(r * 0.1)}"/>${dots}</g>`;
}

const shade = (id: string, from: number, to: number, stops: [number, number][]) =>
  `<defs><linearGradient id="${id}" gradientUnits="userSpaceOnUse" x1="0" x2="0" y1="${from}" y2="${to}">${stops
    .map(([at, dark]) => `<stop offset="${at}" stop-color="#160c08" stop-opacity="${dark}"/>`)
    .join("")}</linearGradient></defs><rect x="0" y="${Math.min(from, to)}" width="${WIDTH}" height="${Math.abs(to - from)}" fill="url(#${id})"/>`;

// ---- Parts -----------------------------------------------------------------------------------

const LOGO = 68;

function head(words: Words, card: ShareCard, right: number): { svg: string; logo: Area | null } {
  const logo = card.logo ? { x: PAD, y: 38, width: LOGO, height: LOGO, radius: 14 } : null;
  const x = PAD + (logo ? LOGO + 20 : 0);
  const name = words.one("head", card.event, right - x, [38, 34, 31], [30, 28]);
  return { logo, svg: (logo ? box(logo, WHITE) : "") + middle(x, 72, name) };
}

function foot(words: Words, card: ShareCard, width: number): string {
  const [name, what] = card.foot;
  const long = what ? name + APART + what : name;
  const text = words.width("text", long, 28) <= width ? long : words.short("text", name, 28, width);
  return line(PAD, FOOT, 28, "text", text, { fill: SOFT, opacity: 0.85 });
}

const TITLES = [84, 76, 68, 62, 56, 50, 46, 42] as const;

/** Tag, game, title and text below each other, in the room from `top` to `bottom`. */
function column(
  words: Words,
  card: ShareCard,
  room: { x: number; width: number; top: number; bottom: number },
  look: { titles?: readonly number[]; most?: number; textLines?: number; at?: "middle" | "bottom"; below?: number } = {},
): { svg: string; top: number; bottom: number } {
  const { x, width } = room;
  const high = room.bottom - room.top - (look.below ?? 0);
  const tag = card.tag;
  const beside = tag ? width - tagWidth(words, tag) - 22 : width;
  const over = card.over ? words.fit("head", card.over, beside, [38, 34], 1) : null;
  // A long name of a game gets a line of its own below the tag.
  const own = over && tag && over.lines[0] !== card.over ? words.fit("head", card.over ?? "", width, [38, 34], 2) : null;
  const upper = (tag ? TAG : over ? heightOf(over) : 0) + (own ? heightOf(own) + 18 : 0);
  const gap = upper ? 22 : 0;
  const texts = (card.text ?? []).filter(Boolean);
  const least = texts.length ? 60 : 0;
  const title = card.title
    ? words.fit("head", card.title, width, look.titles ?? TITLES, (size) =>
        Math.min(look.most ?? 4, Math.floor((high - upper - gap - least - 0.3 * size) / (step(card.title ?? "") * size))),
      )
    : null;
  const used = upper + (title ? gap + heightOf(title) : 0);
  const left = high - used - 20;
  const text = texts.length && left > 40 ? words.parts("text", texts, width, [38, 34], (size) => Math.min(look.textLines ?? 3, Math.floor(left / (step(texts.join("")) * size)))) : null;
  const tall = used + (text ? 20 + heightOf(text) : 0) + (look.below ?? 0);
  let y = look.at === "bottom" ? room.bottom - tall : room.top + Math.max(0, (room.bottom - room.top - tall) / 2);
  const top = y;
  let svg = "";
  if (tag) svg += drawTag(words, tag, x, y);
  if (over && !own) svg += line(tag ? x + tagWidth(words, tag) + 22 : x, tag ? y + TAG / 2 + over.size * 0.34 : y + rise(over.lines[0] ?? "") * over.size, over.size, "head", over.lines[0] ?? "", { fill: WARM });
  if (own) svg += block(x, y + TAG + 18, own, { fill: WARM });
  y += upper;
  if (title) {
    svg += block(x, y + gap, title);
    y += gap + heightOf(title);
  }
  if (text) {
    svg += block(x, y + 20, text, { fill: SOFT });
    y += 20 + heightOf(text);
  }
  return { svg, top, bottom: y };
}

function placeRows(words: Words, places: readonly CardPlace[], x: number, width: number, top: number, bottom: number): string {
  const shown = places.slice(0, 4);
  const each = Math.min(104, (bottom - top) / shown.length);
  return shown
    .map((p, i) => {
      const first = p.rank === 1;
      const y = top + each * (i + 0.5);
      const sizes = first ? [54, 48, 42, 38] : [42, 38, 34];
      const beside = p.note ? words.fit("head", p.name, width - 114 - words.width("text", p.note, 34), sizes, 1) : null;
      // Rather a smaller name than one without the village or the group, but never a cut one.
      const name = beside && !beside.cut ? beside : words.fit("head", p.name, width - 90, sizes, 1);
      const note = name === beside ? p.note : "";
      const after = 114 + words.width("head", name.lines[0] ?? "", name.size);
      return (
        `<circle cx="${x + 34}" cy="${Math.round(y)}" r="${first ? 32 : 27}" fill="${first ? GOLD : CREAM}"/>` +
        middle(x + 34, y, { lines: [String(p.rank)], size: first ? 40 : 32, face: "head" }, { fill: first ? INK : BRAND, anchor: "middle" }) +
        middle(x + 90, y, name, { opacity: first ? 1 : 0.92 }) +
        (note ? middle(x + after, y, { lines: [note], size: 34, face: "text" }, { fill: SOFT }) : "")
      );
    })
    .join("");
}

// ---- Looks -----------------------------------------------------------------------------------

const LINE = WIDTH - 2 * PAD;

/** Event at the left, tag at the right. */
function topOf(words: Words, card: ShareCard): { svg: string; logo: Area | null } {
  const x = card.tag ? WIDTH - PAD - tagWidth(words, card.tag) : WIDTH - PAD;
  const { svg, logo } = head(words, card, x - 28);
  return { logo, svg: svg + (card.tag ? drawTag(words, card.tag, x, 42) : "") };
}

/** Both sides of a match below each other, each number beside the side it belongs to. */
function board(words: Words, card: ShareCard, rows: readonly CardRow[]): Drawing {
  const { svg: top, logo } = topOf(words, card);
  const right = WIDTH - PAD;
  const heads = card.heads ?? [];
  const over = words.one("head", card.over ?? "", LINE, [40, 37, 34], [30]);
  let svg = flower(WIDTH, HEIGHT, 180, 0.6) + top + middle(PAD, over.lines.length > 1 ? 152 : 164, over, { fill: WARM });
  const main = Math.max(0, ...rows.map((r) => words.width("head", r.score ?? "", 92)));
  const counts = Math.max(0, ...rows.map((r) => r.cells?.length ?? 0));
  const cellSize = (text: string) => (/\p{L}/u.test(text) ? 34 : counts > 3 ? 44 : 50);
  const cell = Math.max(0, ...rows.flatMap((r) => (r.cells ?? []).map((c) => words.width("text", c, cellSize(c)))), ...heads.slice(0, -1).map((h) => words.width("text", h, 28)));
  const cellsEnd = right - (main ? main + 44 : 0);
  const spot = (i: number) => cellsEnd - (counts - 1 - i) * (cell + 26);
  const free = (counts ? spot(0) - cell - 30 : main ? right - main - 30 : right) - PAD - 28;
  const down = (heads.length ? 14 : 0) + (card.end ? 0 : 26);
  const versus = card.versus && !main ? words.width("head", card.versus, 36) + 24 : 0;
  const apart = (versus ? 14 : 0) + (card.end ? 0 : 8);
  const centers = [262 + down - apart, 386 + down + apart];
  heads.forEach((text, i) => {
    svg += line(i === heads.length - 1 ? right : spot(i), 214 + (card.end ? 0 : 14), 28, "text", text, { fill: SOFT, anchor: "end", opacity: 0.85 });
  });
  rows.forEach((row, i) => {
    const y = centers[i] ?? 0;
    const opacity = row.lost ? 0.66 : 1;
    svg += box({ x: PAD, y: y - 40, width: 9, height: 80, radius: 4 }, row.won ? GOLD : WARM, row.won ? "" : ' fill-opacity="0.45"');
    svg += middle(PAD + 28, y, words.one("head", row.name, free, main ? [70, 62, 54, 48] : [84, 76, 68, 60, 52], [44, 38]), { opacity });
    if (row.score) svg += middle(right, y, { lines: [row.score], size: 92, face: "head" }, { anchor: "end", opacity });
    (row.cells ?? []).forEach((c, n, all) => {
      const fill = card.running && n === all.length - 1 ? GOLD : SOFT;
      svg += middle(spot(n + counts - all.length), y, { lines: [c], size: cellSize(c), face: "text" }, { fill, anchor: "end", opacity: row.lost ? 0.66 : 1 });
    });
  });
  const half = ((centers[0] ?? 0) + (centers[1] ?? 0)) / 2;
  if (versus) svg += middle(PAD + 28, half, { lines: [card.versus ?? ""], size: 36, face: "head" }, { fill: WARM });
  svg += box({ x: PAD + (versus ? versus + 28 : 0), y: half - 1, width: LINE - (versus ? versus + 28 : 0), height: 2 }, WHITE, ' fill-opacity="0.16"');
  if (card.end) svg += middle(PAD, 502, words.one("head", card.end, LINE, [50, 46, 42, 38], [36, 34]), { fill: GOLD });
  return { back: "dark", photos: [], logo, svg: svg + foot(words, card, LINE - 160) };
}

/** Up to three matches that are on: the score in the middle, each half beside its own side. */
function boards(words: Words, card: ShareCard, matches: NonNullable<ShareCard["matches"]>): Drawing {
  const { svg: top, logo } = topOf(words, card);
  let svg = top;
  const shown = matches.slice(0, 3);
  const few = shown.length < 3;
  const each = few ? 200 : 142;
  const from = 126 + (426 - each * shown.length) / 2;
  const size = few ? 76 : 58;
  const x = WIDTH / 2;
  shown.forEach((match, i) => {
    const y = from + each * i;
    const base = y + each - (few ? 68 : 48);
    svg += box({ x: PAD, y: y + 6, width: LINE, height: each - 12, radius: 20 }, WHITE, ' fill-opacity="0.08"');
    svg += middle(x, y + (few ? 48 : 34), { lines: [words.short("head", match.over, few ? 36 : 32, LINE - 60)], size: few ? 36 : 32, face: "head" }, { fill: WARM, anchor: "middle" });
    svg += middle(x, base, { lines: [DASH], size: size * 0.7, face: "head" }, { fill: GOLD, anchor: "middle" });
    match.rows.forEach((row, n) => {
      const way = n ? 1 : -1;
      const anchor = n ? "start" : "end";
      const wide = words.width("head", row.score ?? "", size);
      const inner = 26 + (wide ? wide + 26 : 0);
      if (row.score) svg += middle(x + way * 26, base, { lines: [row.score], size, face: "head" }, { fill: GOLD, anchor });
      svg += middle(x + way * inner, base, words.one("head", row.name, LINE / 2 - 24 - inner, few ? [56, 50, 44, 40] : [46, 42, 38], [32, 30]), { anchor });
    });
  });
  if (card.more) svg += line(WIDTH - PAD, FOOT, 32, "head", card.more, { fill: WARM, anchor: "end" });
  return { back: "dark", photos: [], logo, svg: svg + foot(words, card, LINE - (card.more ? words.width("head", card.more, 32) + 40 : 160)) };
}

/** At the right edge: one photo in its own shape, or two or three with a line between them. */
function photoAreas(ratios: readonly number[], most: number): Area[] {
  const [first = 1] = ratios;
  if (ratios.length === 1) {
    const width = Math.round(Math.min(most, Math.max(430, HEIGHT * first)));
    return [{ x: WIDTH - width, y: 0, width, height: HEIGHT, fade: 130 }];
  }
  const width = 540;
  const gap = 8;
  const x = WIDTH - width;
  const upper = ratios.length === 2 ? (HEIGHT - gap) / 2 : 366;
  const lower = { y: upper + gap, height: HEIGHT - upper - gap };
  const half = (width - gap) / 2;
  const below = ratios.length === 2 ? [{ x, width, ...lower }] : [{ x, width: half, ...lower }, { x: x + half + gap, width: half, ...lower }];
  return [{ x, y: 0, width, height: upper }, ...below];
}

/** The words at the left, and beside them photos, a large letter or a flower. */
function beside(words: Words, card: ShareCard, ratios: readonly number[]): Drawing {
  const places = (card.places ?? []).slice(0, 4);
  // The names of winners need room for their village or group too.
  const areas = ratios.length ? photoAreas(ratios.slice(0, 3), card.whole ? 780 : places.length ? 590 : 690) : [];
  const [photo] = areas;
  const letter = photo ? "" : (card.initial ?? "");
  const right = photo ? photo.x + (photo.fade ? 30 : -34) : letter ? WIDTH - PAD - 340 : WIDTH - 250;
  const top = head(words, card, photo ? right : WIDTH - PAD);
  const room = { x: PAD, width: right - PAD, top: 126, bottom: 552 };
  let svg = "";
  if (letter) {
    svg += `<circle cx="${WIDTH - PAD - 150}" cy="336" r="150" fill="${CREAM}"/>` + middle(WIDTH - PAD - 150, 336, { lines: [letter], size: 176, face: "head" }, { fill: BRAND, anchor: "middle" });
  } else if (!photo) svg += flower(1080, 400, 300);
  if (places.length) {
    const said = column(words, card, room, { titles: photo ? [54, 48, 42, 38] : [68, 60, 54, 48], most: 2, textLines: 1, below: places.length * (photo ? 74 : 84) });
    const from = said.bottom + 14;
    svg += said.svg + placeRows(words, places, PAD, room.width, from, Math.min(room.bottom + 6, from + places.length * 100));
  } else {
    svg += column(words, card, room, { titles: photo || letter ? TITLES.slice(1) : [92, ...TITLES], most: photo ? 5 : 4, textLines: 4 }).svg;
  }
  return { back: photo ? "blurred" : "warm", photos: areas, logo: top.logo, svg: top.svg + svg + foot(words, card, right - PAD) };
}

/** A wide photo that the card is about, over the whole picture, and few words on a shade. */
function full(words: Words, card: ShareCard): Drawing {
  const top = head(words, card, WIDTH - PAD);
  const said = column(words, { ...card, text: undefined }, { x: PAD, width: LINE, top: 330, bottom: 548 }, { titles: [76, 68, 60, 54, 48, 44], most: 2, at: "bottom" });
  return {
    back: "photo",
    photos: [{ x: 0, y: 0, width: WIDTH, height: HEIGHT }],
    logo: top.logo,
    svg: shade("up", 0, 180, [[0, 0.78], [0.55, 0.45], [1, 0]]) + shade("down", said.top - 130, HEIGHT, [[0, 0], [0.4, 0.62], [1, 0.95]]) + top.svg + said.svg + foot(words, card, LINE),
  };
}

/** `ratios`: width over height of the photos that could be loaded, in the order of the card. */
export function layout(card: ShareCard, ratios: readonly number[], widthOf: WidthOf): Drawing {
  const words = new Words(widthOf);
  if (card.matches?.length) return boards(words, card, card.matches);
  if (card.rows) return board(words, card, card.rows);
  const wide = card.whole && ratios.length === 1 && (ratios[0] ?? 0) >= 1.6;
  return wide ? full(words, card) : beside(words, card, ratios);
}
