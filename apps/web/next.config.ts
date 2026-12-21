import type { NextConfig } from "next";
import createNextIntlPlugin from "next-intl/plugin";
import withSerwistInit from "@serwist/next";

const withNextIntl = createNextIntlPlugin("./src/i18n/request.ts");

const withSerwist = withSerwistInit({
  swSrc: "src/app/sw.ts",
  swDest: "public/sw.js",
  disable: process.env.NODE_ENV === "development",
});

// Old addresses keep working (spec 015 FR-002, FR-006, FR-007), in English and under /hi.
const EVENT_SUB_PAGES =
  "participants|schedule|draws|results|winners|photos|news|info|activities|tv|register";

const MOVED: { source: string; destination: string }[] = [
  { source: "/directory", destination: "/members" },
  { source: "/casual", destination: "/stats" },
  { source: "/casual/new", destination: "/stats/log" },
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
