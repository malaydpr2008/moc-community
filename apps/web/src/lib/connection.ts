/** The answer when a request never reached the site, in the same shape `apiFetch` gives. */
export const OFFLINE_REPLY = {
  ok: false,
  status: 0,
  data: null,
  error: "offline",
  errorBody: null,
} as const;

/**
 * `apiFetch` throws when there is no connection. For actions that need the server, this turns that
 * into an ordinary refusal with the code "offline", so the page can say so and be used again.
 * Any other failure is a bug and is still thrown.
 */
export async function orOffline<T>(request: Promise<T>): Promise<T | typeof OFFLINE_REPLY> {
  try {
    return await request;
  } catch (error) {
    if (error instanceof TypeError) return OFFLINE_REPLY;
    throw error;
  }
}
