import { randomUUID } from "node:crypto";

import type { NextConfig } from "next";
import createNextIntlPlugin from "next-intl/plugin";
import withSerwistInit from "@serwist/next";

const withNextIntl = createNextIntlPlugin("./src/i18n/request.ts");

// The "you are offline" pages, saved on the phone by the service worker. Each build gives them a new
// version, because their HTML points at that build's files.
const offlinePagesVersion = randomUUID();

const withSerwist = withSerwistInit({
  swSrc: "src/app/sw.ts",
  swDest: "public/sw.js",
  // On by default: it reloaded every page when the internet came back, which lost unsaved typing and
  // cut off the first sync. Screens that need fresh data then use `useBackOnline`.
  reloadOnOnline: false,
  // Added here and not with `additionalPrecacheEntries`, which would replace the files from `public/`.
  manifestTransforms: [
    async (entries) => ({
      manifest: [
        ...entries,
        ...["/offline", "/hi/offline"].map((url) => ({ url, revision: offlinePagesVersion, size: 0 })),
      ],
      warnings: [],
    }),
  ],
  disable: process.env.NODE_ENV === "development",
});

// Old addresses keep working (spec 015 FR-002, FR-006, FR-007), in English and under /hi.
// Every page folder under events/[slug] must be named here; `event-pages.test.ts` checks it.
const EVENT_SUB_PAGES =
  "participants|people|schedule|draws|results|winners|photos|news|info|activities|tv|digitize|register|invoice|nominations|receipts|bracket|matches";

const MOVED: { source: string; destination: string }[] = [
  { source: "/directory", destination: "/members" },
  { source: "/casual", destination: "/stats" },
  { source: "/casual/new", destination: "/stats/log" },
  // Links shared before the page was renamed (ADR 0010).
  { source: "/events/:slug/register/:rest*", destination: "/events/:slug/digitize/:rest*" },
  {
    source: `/events/:slug/:activity((?!(?:${EVENT_SUB_PAGES})$)[^/]+)`,
    destination: "/events/:slug/activities/:activity",
  },
];

const nextConfig: NextConfig = {
  reactStrictMode: true,
  async redirects() {
    return MOVED.flatMap(({ source, destination }) => [
      { source, destination, permanent: true },
      { source: `/hi${source}`, destination: `/hi${destination}`, permanent: true },
    ]);
  },
};

export default withSerwist(withNextIntl(nextConfig));
