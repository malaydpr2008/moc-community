import { randomUUID } from "node:crypto";

import type { NextConfig } from "next";
import createNextIntlPlugin from "next-intl/plugin";
import withSerwistInit from "@serwist/next";

const withNextIntl = createNextIntlPlugin("./src/i18n/request.ts");

// The "you are offline" pages, saved on the phone by the service worker. Each build gives them a new
// version, because their HTML points at that build's files.
const offlinePagesVersion = randomUUID();

// On the phone the app keeps only what these pages need: the frame of the site, the pages and the texts. All files
// of the site are 1.5 MB, and on a slow line they came before the first photos.
const OFFLINE_PARTS = ["main-app", "app/[locale]/layout", "app/[locale]/offline/page"];
const TEXTS = /\/texts-(en|hi)\b/;
type Build = { entrypoints: ReadonlyMap<string, { getFiles(): readonly string[] }> };

function offlineFiles({ entrypoints }: Build): string[] {
  return OFFLINE_PARTS.flatMap((part) => {
    const files = entrypoints.get(part)?.getFiles();
    if (!files) throw new Error(`The offline pages need "${part}", and this build has no such part.`);
    return [...files];
  });
}

const withSerwist = withSerwistInit({
  swSrc: "src/app/sw.ts",
  swDest: "public/sw.js",
  // On by default: it reloaded every page when the internet came back, which lost unsaved typing and
  // cut off the first sync. Screens that need fresh data then use `useBackOnline`.
  reloadOnOnline: false,
  // In place of all files from `public/`, which would come by themselves: these pages show none of them.
  additionalPrecacheEntries: ["/offline", "/hi/offline"].map((url) => ({ url, revision: offlinePagesVersion })),
  manifestTransforms: [
    async (entries, build) => {
      const needed = offlineFiles(build as Build);
      return { manifest: entries.filter(({ url }) => TEXTS.test(url) || needed.some((file) => url.endsWith(file))), warnings: [] };
    },
  ],
  disable: process.env.NODE_ENV === "development",
});

// Old addresses keep working (spec 015 FR-002, FR-006, FR-007), in English and under /hi.
// Every page folder under events/[slug] must be named here; `event-pages.test.ts` checks it.
const EVENT_SUB_PAGES =
  "participants|people|schedule|draws|results|winners|photos|news|info|activities|tv|monitor|digitize|register|invoice|nominations|volunteer|receipts|bracket|matches";

type Moved = {
  source: string;
  destination: string;
  has?: { type: "query"; key: string; value: string }[];
};

const MOVED: Moved[] = [
  { source: "/directory", destination: "/members" },
  { source: "/casual", destination: "/stats" },
  { source: "/casual/new", destination: "/stats/log" },
  // Links shared before the page was renamed (ADR 0010).
  { source: "/events/:slug/register/:rest*", destination: "/events/:slug/digitize/:rest*" },
  // The site gives no invoices any more (ADR 0012): old links lead to the person, or to the list.
  {
    source: "/events/:slug/invoice",
    has: [{ type: "query", key: "person", value: "(?<number>P-\\d+)" }],
    destination: "/events/:slug/people/:number",
  },
  { source: "/events/:slug/invoice", destination: "/events/:slug/participants" },
  { source: "/work/events/:slug/invoices", destination: "/work/events/:slug/people" },
  // Earlier icons: a phone that still has an older build asks for them when an alert comes.
  { source: "/icons/icon-192.png", destination: "/icons/portrait-192.png" },
  { source: "/icons/logo-192.png", destination: "/icons/portrait-192.png" },
  { source: "/icons/alert-96.png", destination: "/icons/megaphone-96.png" },
  {
    source: `/events/:slug/:activity((?!(?:${EVENT_SUB_PAGES})$)[^/]+)`,
    destination: "/events/:slug/activities/:activity",
  },
];

const nextConfig: NextConfig = {
  reactStrictMode: true,
  // Everybody gets the title, the manifest and the icons in the <head>. By itself Next.js does that only for some
  // robots and page tests, and sends them to people later, in the <body>. No browser looks for the manifest there,
  // so no phone could install the app.
  htmlLimitedBots: /.*/,
  async redirects() {
    return MOVED.flatMap(({ source, destination, has }) => [
      { source, destination, has, permanent: true },
      { source: `/hi${source}`, destination: `/hi${destination}`, has, permanent: true },
    ]);
  },
};

export default withSerwist(withNextIntl(nextConfig));
