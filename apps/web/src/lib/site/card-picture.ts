/**
 * Spec 078: draws the picture of a link (`events/card-layout.ts` says where everything stands). Only on the server.
 * `next/og` cannot join Hindi letters. sharp draws them with the same library as Linux desktops do (ADR 0032).
 */
import { join } from "node:path";

import sharp, { type OverlayOptions, type Sharp } from "sharp";

import { type Area, type Drawing, type Face, FACES, HEIGHT, layout, readable, type ShareCard, WIDTH, wordsOf } from "../events/card-layout.ts";

// The home server has little memory, and a picture is small.
sharp.cache(false);
sharp.concurrency(1);

const FONTS = join(process.cwd(), "public", "og-fonts");
const FILES: [family: string, file: string][] = [
  ["Card Head", "card-head.ttf"],
  ["Card Head Hindi", "card-head-hindi.ttf"],
  ["Card Text", "card-text.ttf"],
  ["Card Text Hindi", "card-text-hindi.ttf"],
];

/** WhatsApp leaves out a picture above 600 KB, and on a slow line one that takes long. */
const LARGEST = 290_000;

let ready: Promise<unknown> | null = null;
/** The first text drawn with a font file makes the font known, also for the words in a drawing. */
function fonts(): Promise<unknown> {
  ready ??= Promise.all(FILES.map(([family, file]) => sharp({ text: { text: "x", font: `${family} 20`, fontfile: join(FONTS, file), dpi: 72 } }).metadata())).catch((error) => {
    ready = null;
    throw error;
  });
  return ready;
}

const escape = (text: string) => text.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");

async function inkOf(face: Face, text: string): Promise<number> {
  const { width } = await sharp({ text: { text: escape(text), font: `${FACES[face]} 100`, dpi: 72 } }).metadata();
  return width ?? 0;
}

/** Widths of words at size 100. The same names come again and again. */
const known = new Map<string, number>();
const KNOWN_MOST = 5000;

async function measure(words: readonly string[]): Promise<(face: Face, word: string) => number> {
  await fonts();
  const wanted = (["head", "text"] as const).flatMap((face) => ["", ...words].map((word) => ({ face, word, key: `${face}:${word}` })));
  const missing = wanted.filter(({ key }) => !known.has(key));
  if (known.size + missing.length > KNOWN_MOST) known.clear();
  // Between two bars a word has the width that it takes in a line, also a space at its end.
  const all = known.size ? missing : wanted;
  await Promise.all(all.map(async ({ face, word, key }) => known.set(key, await inkOf(face, `|${word}|`))));
  return (face, word) => {
    const bars = known.get(`${face}:`) ?? 0;
    const width = known.get(`${face}:${word}`);
    // A word that was cut is not measured: about as wide as its letters usually are.
    return width === undefined ? word.length * 58 : width - bars;
  };
}

const round = (n: number) => Math.round(n);

/** The most interesting part of a photo, in the shape of its place. */
async function cut(photo: Buffer, { width, height, fade }: Area): Promise<Buffer> {
  const [w, h] = [round(width), round(height)];
  const picture = sharp(photo).rotate().resize(w, h, { fit: "cover", position: sharp.strategy.attention });
  if (!fade) return picture.removeAlpha().png({ compressionLevel: 0 }).toBuffer();
  const mask = `<svg xmlns="http://www.w3.org/2000/svg" width="${w}" height="${h}"><defs><linearGradient id="f"><stop offset="0" stop-opacity="0"/><stop offset="${fade / w / 2}" stop-opacity="0.45"/><stop offset="${fade / w}"/></linearGradient></defs><rect width="100%" height="100%" fill="url(#f)"/></svg>`;
  return picture.ensureAlpha().composite([{ input: Buffer.from(mask), blend: "dest-in" }]).png({ compressionLevel: 0 }).toBuffer();
}

const GROUNDS = {
  dark: ["#2b1a12", "#1c1917", "#120d0b"],
  warm: ["#c2430f", "#a5340a", "#6f2205"],
} as const;

const ground = ([a, b, c]: readonly [string, string, string]) =>
  Buffer.from(
    `<svg xmlns="http://www.w3.org/2000/svg" width="${WIDTH}" height="${HEIGHT}"><defs><linearGradient id="g" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="${a}"/><stop offset="0.5" stop-color="${b}"/><stop offset="1" stop-color="${c}"/></linearGradient></defs><rect width="100%" height="100%" fill="url(#g)"/></svg>`,
  );

/** The colours of the photo behind the words, soft and dark enough to read white letters. */
async function blurred(photo: Buffer): Promise<Buffer> {
  const small = await sharp(photo).rotate().resize(150, 79, { fit: "cover" }).removeAlpha().blur(9).modulate({ brightness: 0.5, saturation: 1.15 }).png().toBuffer();
  const dark = Buffer.from(`<svg xmlns="http://www.w3.org/2000/svg" width="${WIDTH}" height="${HEIGHT}"><rect width="100%" height="100%" fill="#1a0f0a" fill-opacity="0.58"/></svg>`);
  const large = await sharp(small).resize(WIDTH, HEIGHT, { fit: "fill", kernel: "cubic" }).png({ compressionLevel: 0 }).toBuffer();
  return sharp(large).composite([{ input: dark }]).png({ compressionLevel: 0 }).toBuffer();
}

/** A logo as it is, whole, on its white tile. */
async function logoOn(logo: Buffer, area: Area): Promise<OverlayOptions> {
  const inner = round(area.width) - 8;
  const input = await sharp(logo).rotate().resize(inner, inner, { fit: "contain", background: "#ffffff00" }).ensureAlpha().png().toBuffer();
  return { input, left: round(area.x) + 4, top: round(area.y) + 4 };
}

async function toJpeg(picture: Sharp): Promise<Buffer> {
  const whole = await picture.png({ compressionLevel: 0 }).toBuffer();
  let made = Buffer.alloc(0);
  for (const quality of [84, 72, 60]) {
    made = await sharp(whole).flatten({ background: "#1c1917" }).jpeg({ quality, mozjpeg: false }).toBuffer();
    if (made.length <= LARGEST) break;
  }
  return made;
}

async function draw({ back, photos: areas, logo: spot, svg }: Drawing, photos: readonly Buffer[], logo: Buffer | null): Promise<Buffer> {
  const [first] = photos;
  const base = first && back === "photo" ? cut(first, { x: 0, y: 0, width: WIDTH, height: HEIGHT }) : first && back === "blurred" ? blurred(first) : ground(back === "dark" ? GROUNDS.dark : GROUNDS.warm);
  const framed = back === "photo" ? [] : areas;
  const layers = await Promise.all(
    framed.flatMap((area, i) => {
      const photo = photos[i];
      return photo ? [cut(photo, area).then((input): OverlayOptions => ({ input, left: round(area.x), top: round(area.y) }))] : [];
    }),
  );
  const above = Buffer.from(`<svg xmlns="http://www.w3.org/2000/svg" width="${WIDTH}" height="${HEIGHT}">${svg}</svg>`);
  const mark = logo && spot ? [await logoOn(logo, spot)] : [];
  return toJpeg(sharp(await base).composite([...layers, { input: above, left: 0, top: 0 }, ...mark]));
}

/** `load` gives a photo or a logo, or null when it is not there (any more). The card is then drawn without it. */
export async function drawCard(said: ShareCard, load: (path: string) => Promise<Buffer | null>): Promise<Buffer> {
  const card = readable(said);
  const size = async (path: string) => {
    const data = await load(path);
    if (!data) return null;
    try {
      const { width = 0, height = 0, orientation = 1 } = await sharp(data).metadata();
      if (!width || !height) return null;
      return { data, ratio: orientation > 4 ? height / width : width / height };
    } catch {
      return null;
    }
  };
  const [logo, ...photos] = await Promise.all([card.logo ? size(card.logo) : null, ...(card.photos ?? []).map(size)]);
  const there = photos.filter((p) => p !== null);
  const widthOf = await measure(wordsOf(card));
  const drawing = layout({ ...card, logo: logo ? card.logo : null }, there.map((p) => p.ratio), widthOf);
  return draw(drawing, there.map((p) => p.data), logo?.data ?? null);
}

/** A smaller copy of a large picture, such as the one of the site. */
export function smallPicture(data: Buffer): Promise<Buffer> {
  return toJpeg(sharp(data).rotate().resize(WIDTH, WIDTH, { fit: "inside", withoutEnlargement: true }));
}
