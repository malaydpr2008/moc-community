/**
 * The app keeps no answers and no pages on the phone any more (ADR 0022). Phones that used an older
 * version still have some: these are removed. The page that says "no internet" is the only one kept.
 */
type CacheStoreLike = Pick<CacheStorage, "keys" | "open" | "delete">;

/** Caches of earlier versions that held answers or pages, and nothing else. */
const OLD_CACHES = ["public-answers", "control-page", "apis", "pages", "pages-rsc", "pages-rsc-prefetch"];

/**
 * How the service worker asks for the "you are offline" pages it saves. Without cookies, so saving the
 * Hindi copy never changes the reader's language, and with the page's own language named, so the
 * server doesn't send the other one. Any other request is left as it is.
 */
export function offlinePageRequest(request: Request): Request {
  const { pathname } = new URL(request.url);
  if (pathname !== "/offline" && pathname !== "/hi/offline") return request;
  return new Request(request, {
    credentials: "omit",
    headers: { "Accept-Language": pathname.startsWith("/hi/") ? "hi" : "en" },
  });
}

/** Remove what earlier versions of the app kept. Files of the app itself stay. */
export async function removeKeptCopies(store: CacheStoreLike): Promise<void> {
  for (const name of await store.keys()) {
    if (OLD_CACHES.includes(name)) {
      await store.delete(name);
      continue;
    }
    const cache = await store.open(name);
    for (const request of await cache.keys()) {
      if (new URL(request.url).pathname.startsWith("/api/")) await cache.delete(request);
    }
  }
}

/** The same at sign-out, and when another person signs in. */
export async function forgetAnswers(
  store: CacheStoreLike | undefined = globalThis.caches,
): Promise<void> {
  if (!store) return; // Not a secure page, or a browser without storage.
  try {
    await removeKeptCopies(store);
  } catch {
    // Signing in or out must never fail because of storage.
  }
}
