import { readFile } from "node:fs/promises";
import { join } from "node:path";

import { routing } from "@/i18n/routing";
import { CARD_KINDS, type CardKind, linkCard, pictureOf } from "@/lib/site/share-card";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";

type Props = { params: Promise<{ locale: string; slug: string; kind: string; file: string }> };

/** As the photos in it: at most a minute in a browser, never in a copy between here and there, and not for search engines. */
const HEADERS = { "Cache-Control": "private, max-age=60", "X-Robots-Tag": "noindex" };

/** The picture above the title when somebody sends a link (spec 078), always with the newest. */
export async function GET(_: Request, { params }: Props): Promise<Response> {
  const { locale, slug, kind, file } = await params;
  const id = /^(.+)\.jpg$/.exec(decodeURIComponent(file))?.[1];
  if (!id || !routing.locales.includes(locale as "en") || !CARD_KINDS.includes(kind as CardKind)) return new Response(null, { status: 404 });
  const card = await linkCard(locale, slug, kind as CardKind, id);
  if (!card) return new Response(null, { status: 404, headers: HEADERS });
  try {
    return new Response(new Uint8Array(await pictureOf(card.picture)), { headers: { ...HEADERS, "Content-Type": "image/jpeg" } });
  } catch (error) {
    console.error("The picture of a link could not be drawn.", error);
    const plain = await readFile(join(process.cwd(), "public", "og-default.png"));
    return new Response(new Uint8Array(plain), { headers: { ...HEADERS, "Content-Type": "image/png" } });
  }
}
