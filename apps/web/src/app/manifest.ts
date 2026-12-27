import type { MetadataRoute } from "next";

import { getSite } from "@/lib/site/server";

// The installed app's name comes from the site settings (spec 015 FR-008). The build cannot ask for them, so nothing
// is prepared there: else the first phone after each update would get the app under a name that is nobody's.
export const dynamic = "force-dynamic";

export default async function manifest(): Promise<MetadataRoute.Manifest> {
  const site = await getSite();
  return {
    name: site.nameEn,
    short_name: site.shortName || site.nameEn,
    description: site.taglineEn || `${site.nameEn}: events, results and news (English & Hindi).`,
    start_url: "/",
    display: "standalone",
    background_color: "#FAFAF9",
    theme_color: "#B93A0B",
    // An installed app keeps its icon as long as the address here stays the same: a new picture needs a new file name.
    icons: [
      {
        src: "/icons/portrait-192.png",
        sizes: "192x192",
        type: "image/png",
      },
      {
        src: "/icons/portrait-512.png",
        sizes: "512x512",
        type: "image/png",
      },
      // Android cuts its own shape out of these two, so the ring keeps its distance from the edge.
      {
        src: "/icons/portrait-maskable-192.png",
        sizes: "192x192",
        type: "image/png",
        purpose: "maskable",
      },
      {
        src: "/icons/portrait-maskable-512.png",
        sizes: "512x512",
        type: "image/png",
        purpose: "maskable",
      },
    ],
  };
}
