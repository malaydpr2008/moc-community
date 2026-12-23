/** The answer when a request never reached the site, in the same shape `apiFetch` gives. */
export const OFFLINE_REPLY = {
  ok: false,
  status: 0,
  data: null,
  error: "offline",
  errorBody: null,
} as const;

/** What to say about the connection in the reader's language; `AuthProvider` sets them. */
const words = {
  offline: "No internet. Try again when you are connected.",
  failed: "The site did not answer. Please try again in a moment.",
};

export function setConnectionWords(offline: string, failed: string): void {
  Object.assign(words, { offline, failed });
}

/** Why a request was refused, ready to show: the site's own reason, or that there is no internet. */
export function plainError(reply: { status?: number; error: string | null }): string | null {
  if (reply.status === 0) return words.offline;
  return (reply.status ?? 0) >= 500 ? words.failed : reply.error;
}

/**
 * `apiFetch` itself answers with status 0 when there is no connection. This does the same for a
 * request that is made in another way, or for several of them together. Any other failure is a bug
 * and is still thrown.
 */
export async function orOffline<T>(request: Promise<T>): Promise<T | typeof OFFLINE_REPLY> {
  try {
    return await request;
  } catch (error) {
    if (error instanceof TypeError) return OFFLINE_REPLY;
    throw error;
  }
}
