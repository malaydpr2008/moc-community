import { absoluteUrl, getSite } from "@/lib/site/server";
import { sitePicture } from "@/lib/site/share-card";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";

/** The picture from the site settings for links to other pages. The uploaded file is often too large for WhatsApp. */
export async function GET(): Promise<Response> {
  const { coverUrl } = await getSite();
  if (!coverUrl) return Response.redirect(absoluteUrl("/og-default.png") ?? "", 307);
  try {
    const small = new Uint8Array(await sitePicture(coverUrl));
    return new Response(small, { headers: { "Cache-Control": "public, max-age=3600", "Content-Type": "image/jpeg" } });
  } catch {
    return Response.redirect(absoluteUrl(coverUrl) ?? "", 307);
  }
}
