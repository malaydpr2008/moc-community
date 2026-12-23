import { defaultCache } from "@serwist/next/worker";
import type { PrecacheEntry, SerwistGlobalConfig } from "serwist";
import { ExpirationPlugin, NetworkFirst, Serwist } from "serwist";

import {
  CONTROL_PAGE_CACHE,
  isControlPage,
  mayKeepAnswer,
  offlinePageRequest,
  PUBLIC_ANSWERS_CACHE,
  removeOldAnswers,
  renewControlPages,
} from "../lib/offline-copies";

declare global {
  interface WorkerGlobalScope extends SerwistGlobalConfig {
    __SW_MANIFEST: (PrecacheEntry | string)[] | undefined;
  }
}

declare const self: ServiceWorkerGlobalScope;

const serwist = new Serwist({
  precacheEntries: self.__SW_MANIFEST,
  precacheOptions: {
    plugins: [{ requestWillFetch: async ({ request }) => offlinePageRequest(request) }],
  },
  skipWaiting: true,
  clientsClaim: true,
  navigationPreload: true,
  runtimeCaching: [
    {
      // Must come first: the default rules store every API answer, private ones too.
      matcher: ({ sameOrigin, url }) => sameOrigin && url.pathname.startsWith("/api/"),
      method: "GET",
      handler: new NetworkFirst({
        cacheName: PUBLIC_ANSWERS_CACHE,
        networkTimeoutSeconds: 10,
        plugins: [
          { cacheWillUpdate: async ({ response }) => (mayKeepAnswer(response) ? response : null) },
          new ExpirationPlugin({ maxEntries: 32, maxAgeSeconds: 24 * 60 * 60 }),
        ],
      }),
    },
    {
      matcher: ({ sameOrigin, url, request }) =>
        sameOrigin && request.mode === "navigate" && isControlPage(url.pathname),
      handler: new NetworkFirst({
        cacheName: CONTROL_PAGE_CACHE,
        networkTimeoutSeconds: 6,
        matchOptions: { ignoreVary: true, ignoreSearch: true },
      }),
    },
    ...defaultCache,
  ],
  fallbacks: {
    entries: [
      {
        url: "/hi/offline",
        matcher({ request }) {
          if (request.destination !== "document") return false;
          const { pathname } = new URL(request.url);
          return pathname === "/hi" || pathname.startsWith("/hi/");
        },
      },
      {
        url: "/offline",
        matcher({ request }) {
          return request.destination === "document";
        },
      },
    ],
  },
});

// Sync goes straight to the server. Nothing of it is ever stored, and through the worker a download
// would go on after its page was closed or loaded again, until no connection was left for the pages.
self.addEventListener("fetch", (event: FetchEvent) => {
  const url = new URL(event.request.url);
  if (url.origin === self.location.origin && url.pathname.startsWith("/api/v1/sync/")) {
    event.stopImmediatePropagation();
  }
});

serwist.addEventListeners();

self.addEventListener("activate", (event: ExtendableEvent) => {
  event.waitUntil(removeOldAnswers(self.caches).then(() => renewControlPages(self.caches)));
});

// Phone alerts (spec 019, Part C): show what the server sent and open the event when tapped.
type AlertPayload = { title?: string; body?: string; url?: string; tag?: string };

self.addEventListener("push", (event: PushEvent) => {
  let data: AlertPayload = {};
  try {
    data = (event.data?.json() as AlertPayload) ?? {};
  } catch {
    data = { body: event.data?.text() };
  }
  const url = data.url && data.url.startsWith("/") ? data.url : "/";
  event.waitUntil(
    Promise.all([
      self.registration.showNotification(data.title || self.location.hostname, {
        body: data.body ?? "",
        tag: data.tag,
        icon: "/icons/icon-192.png",
        badge: "/icons/icon-192.png",
        data: { url },
      }),
      // An open page asks at once what is new, for the bell (spec 056).
      self.clients
        .matchAll({ type: "window", includeUncontrolled: true })
        .then((pages) => pages.forEach((page) => page.postMessage({ type: "alert" }))),
    ]),
  );
});

self.addEventListener("notificationclick", (event: NotificationEvent) => {
  event.notification.close();
  const url = new URL((event.notification.data as { url?: string } | null)?.url ?? "/", self.location.origin).href;
  event.waitUntil(
    (async () => {
      const windows = await self.clients.matchAll({ type: "window", includeUncontrolled: true });
      for (const client of windows) {
        if (client.url === url && "focus" in client) return client.focus();
      }
      return self.clients.openWindow(url);
    })(),
  );
});
