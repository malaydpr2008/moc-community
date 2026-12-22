import type { MetadataRoute } from "next";

import { getSite } from "@/lib/site/server";

// The installed app's name comes from the site settings (spec 015 FR-008).
export const revalidate = 300;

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
    icons: [
      {
        src: "/icons/icon-192.png",
        sizes: "192x192",
        type: "image/png",
      },
      {
        src: "/icons/icon-512.png",
        sizes: "512x512",
        type: "image/png",
      },
      {
        src: "/icons/icon-512-maskable.png",
        sizes: "512x512",
        type: "image/png",
        purpose: "maskable",
      },
    ],
  };
}
