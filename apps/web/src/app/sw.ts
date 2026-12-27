import { defaultCache } from "@serwist/next/worker";
import type { PrecacheEntry, SerwistGlobalConfig } from "serwist";
import { NetworkOnly, Serwist } from "serwist";

import { offlinePageRequest, removeKeptCopies } from "../lib/offline-copies";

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
    // These come first: the default rules would keep answers and pages. Everything is asked from the
    // server (ADR 0022); only files of the app itself, such as scripts and pictures, are kept.
    {
      matcher: ({ sameOrigin, url }) => sameOrigin && url.pathname.startsWith("/api/"),
      method: "GET",
      handler: new NetworkOnly(),
    },
    {
      matcher: ({ sameOrigin, request }) => sameOrigin && (request.mode === "navigate" || request.headers.get("RSC") === "1"),
      handler: new NetworkOnly(),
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
  event.waitUntil(removeKeptCopies(self.caches));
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
        icon: "/icons/portrait-192.png",
        // Android shows only the shape of this one, in one colour. A full picture would be a plain square.
        badge: "/icons/megaphone-96.png",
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
