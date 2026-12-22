/**
 * Answers from the site's API that the service worker keeps for use without internet
 * (spec 027 FR-026/FR-035). Only what the server marks "public" is ever stored; staff pages, a
 * member's own details and receipt photos are not.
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
