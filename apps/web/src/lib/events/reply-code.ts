/** The parts of an `apiFetch` (or `orOffline`) reply needed to explain a refusal. */
export type RefusedReply = {
  status: number;
  error: string | null;
  errorBody?: Record<string, unknown> | null;
};

const CODE_PATTERN = /^[a-z0-9_]+$/;

/**
 * The reason a request was refused, as a message key: "offline" when it never reached the site,
 * "rate_limited" when the site asked to slow down, otherwise the API's own `code`. A refusal with
 * no code of its own comes from the sign-in check: 401 is "login_required", and 403 is
 * "signed_out_or_forbidden" (a session that ended looks the same as a missing permission).
 * Returns "" when there is nothing usable, so the caller shows its general message. The API's
 * `detail` text is never returned: it is English or a bare code, and must not reach the screen.
 */
export function replyCode(reply: RefusedReply): string {
  if (reply.status === 0 || reply.error === "offline") return "offline";
  if (reply.status === 429) return "rate_limited";
  const code = reply.errorBody?.code;
  if (typeof code === "string" && CODE_PATTERN.test(code)) return code;
  if (reply.status === 401) return "login_required";
  if (reply.status === 403) return "signed_out_or_forbidden";
  return "";
}
