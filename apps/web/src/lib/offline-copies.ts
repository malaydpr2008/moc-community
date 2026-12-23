/**
 * Answers from the site's API that the service worker keeps for use without internet
 * (spec 027 FR-026/FR-035). Only what the server marks "public" is ever stored; staff pages, a
 * member's own details are not.
 */
export const PUBLIC_ANSWERS_CACHE = "public-answers";

type AnswerLike = Pick<Response, "status" | "headers">;
type CacheStoreLike = Pick<CacheStorage, "keys" | "open" | "delete">;

export function mayKeepAnswer(response: AnswerLike): boolean {
  if (response.status !== 200) return false;
  const rules = (response.headers.get("Cache-Control") ?? "")
    .toLowerCase()
    .split(",")
    .map((rule) => rule.trim());
  return rules.includes("public") && !rules.includes("private") && !rules.includes("no-store");
}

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

/**
 * The page of Control itself, so that it also opens without internet when it was reached through a
 * link. It holds no data; the last board is in the phone's database (spec 046).
 */
export const CONTROL_PAGE_CACHE = "control-page";

export const isControlPage = (pathname: string): boolean => /^(\/hi)?\/work\/events\/[^/]+\/control\/?$/.test(pathname);

/** Keep the page that is open now. */
export async function keepControlPage(
  pathname: string,
  store: CacheStoreLike | undefined = globalThis.caches,
  get: (url: string) => Promise<Response> = (url) => fetch(url),
): Promise<void> {
  if (!store || !isControlPage(pathname)) return;
  try {
    const answer = await get(pathname);
    if (answer.ok && !answer.redirected) await (await store.open(CONTROL_PAGE_CACHE)).put(pathname, answer);
  } catch {
    // No internet or no space: the older copy stays.
  }
}

/** After an update of the app an old copy asks for files that are gone, so fetch it again. */
export async function renewControlPages(
  store: CacheStoreLike,
  get?: (url: string) => Promise<Response>,
): Promise<void> {
  const cache = await store.open(CONTROL_PAGE_CACHE);
  for (const request of await cache.keys()) {
    const { pathname } = new URL(request.url);
    await cache.delete(request);
    await keepControlPage(pathname, store, get);
  }
}

/** Remove the API answers that earlier versions of the app stored without asking the server. */
export async function removeOldAnswers(store: CacheStoreLike): Promise<void> {
  for (const name of await store.keys()) {
    if (name === PUBLIC_ANSWERS_CACHE) continue;
    if (name === "apis") {
      await store.delete(name);
      continue;
    }
    const cache = await store.open(name);
    for (const request of await cache.keys()) {
      if (new URL(request.url).pathname.startsWith("/api/")) await cache.delete(request);
    }
  }
}

/** Forget every stored API answer: at sign-out, and when another person signs in. */
export async function forgetAnswers(
  store: CacheStoreLike | undefined = globalThis.caches,
): Promise<void> {
  if (!store) return; // Not a secure page, or a browser without offline storage.
  try {
    await store.delete(PUBLIC_ANSWERS_CACHE);
    await removeOldAnswers(store);
  } catch {
    // Signing in or out must never fail because of offline storage.
  }
}
