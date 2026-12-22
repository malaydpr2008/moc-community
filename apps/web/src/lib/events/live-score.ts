/** Spec 031 Part D: small rules for the public live score (match page and live banner). */

export const LIVE_POLL_MS = 12_000;

/** Whole minutes since `since` (ms), never below 0. */
export function minutesSince(since: number, now: number): number {
  return Math.max(0, Math.floor((now - since) / 60_000));
}

const FINISHED = new Set(["COMPLETED", "CANCELLED", "WALKOVER"]);

/** Keep asking while the match is not finished. */
export function keepPolling(status: string | undefined, matchOver: boolean | undefined): boolean {
  return !FINISHED.has(status ?? "") && !matchOver;
}

export interface ChaseFacts {
  need: number;
  balls: number;
}

/** "Need N off M balls" facts from a saved `score_payload.live` block, when a chase is on. */
export function chaseFrom(payload: unknown): ChaseFacts | null {
  if (!payload || typeof payload !== "object") return null;
  const live = (payload as Record<string, unknown>).live;
  if (!live || typeof live !== "object") return null;
  const l = live as Record<string, unknown>;
  const need = l.need_runs;
  const balls = l.balls_left;
  if (typeof need !== "number" || typeof balls !== "number" || l.match_over) return null;
  if (need <= 0) return null;
  return { need, balls };
}
