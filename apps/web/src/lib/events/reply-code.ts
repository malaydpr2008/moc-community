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

/** The parts of a refused offline-sync change (`SyncRejectedItem`) needed to explain it. */
export type SyncRefusal = {
  status: string;
  error_code?: string | null;
  detail?: string | null;
};

/**
 * Turns a change the site refused during sync into a `RefusedReply`, so screens explain it the
 * same way as a refused request. The site's code (or a `detail` that is itself a code) is kept;
 * an English sentence is dropped. A permission refusal with no usable code becomes "forbidden".
 */
export function syncRejectionReply(rejection: SyncRefusal): RefusedReply {
  const forbidden = rejection.status === "REJECTED_FORBIDDEN";
  const candidates = [rejection.error_code, rejection.detail].map((v) => (v ?? "").trim());
  const code =
    candidates.find((v) => CODE_PATTERN.test(v)) ?? (forbidden ? "forbidden" : "");
  return {
    status: forbidden ? 403 : 400,
    error: rejection.detail ?? null,
    errorBody: code ? { code } : null,
  };
}
