/**
 * Saves go straight to the server (ADR 0022). A save is either confirmed by the server or refused
 * while the person is still looking at it; it never waits on the phone. Pure: tested in plain Node.
 *
 * What an older version of the app left waiting on a phone has no `direct_at`. It is still sent as
 * before and never thrown away.
 */

/** The site could not be reached, or did not answer: the save is taken back. */
export const NOT_REACHED = "not_reached";
/** The person has to sign in again before anything can be saved. */
export const SIGN_IN_AGAIN = "sign_in_again";

/** A save this old was left behind by a page that was closed. It must not go out late by itself. */
export const TOO_OLD_MS = 90_000;
const TRIES = 3;
const PAUSE_MS = 1_200;

export interface DirectItem {
  mutation_id: string;
  entity_id: string;
  direct_at?: number;
}

export interface DirectResult {
  mutation_id: string;
  entity_id: string;
  status: string;
  error_code?: string | null;
  detail?: string | null;
  server_version?: number | null;
  /** With `changed_meanwhile`: the values that count now. */
  current?: Record<string, unknown> | null;
}

export interface DirectReply {
  ok: boolean;
  status: number;
  data: { results: DirectResult[] } | null;
  error: string | null;
}

export interface Sent {
  results: DirectResult[];
  signInAgain: boolean;
  /** The site did not answer for all of them: do not go on with a download. */
  notReached: boolean;
}

const refuse = (item: DirectItem, code: string): DirectResult => ({
  mutation_id: item.mutation_id,
  entity_id: item.entity_id,
  status: "REJECTED",
  error_code: code,
  detail: code,
});

const later = (item: DirectItem, detail: string): DirectResult => ({
  mutation_id: item.mutation_id,
  entity_id: item.entity_id,
  status: "TRY_AGAIN",
  detail,
});

/**
 * Send these saves and give every one of them an answer. The same id is sent again after a lost
 * answer, and the server knows it, so nothing is counted twice.
 */
export async function sendNow<T extends DirectItem>(
  batch: T[],
  post: (items: T[]) => Promise<DirectReply>,
  options: { online: () => boolean; now?: () => number; pause?: (ms: number) => Promise<void> },
): Promise<Sent> {
  const now = options.now ?? Date.now;
  const pause = options.pause ?? ((ms: number) => new Promise((done) => setTimeout(done, ms)));
  const results: DirectResult[] = [];
  const answer = (item: T, code: string, detail = code) =>
    results.push(item.direct_at === undefined ? later(item, detail) : refuse(item, code));

  let left: T[] = [];
  for (const item of batch) {
    if (item.direct_at !== undefined && now() - item.direct_at > TOO_OLD_MS) answer(item, NOT_REACHED);
    else left.push(item);
  }

  let detail = "offline";
  let notReached = false;
  for (let turn = 1; left.length > 0 && turn <= TRIES; turn += 1) {
    if (!options.online()) {
      notReached = true;
      break;
    }
    if (turn > 1) await pause(PAUSE_MS * (turn - 1));
    const reply = await post(left);
    if (reply.status === 401 || reply.status === 403) {
      for (const item of left) answer(item, SIGN_IN_AGAIN);
      return { results, signInAgain: true, notReached: true };
    }
    notReached = !reply.ok || !reply.data;
    if (reply.ok && reply.data) {
      const byId = new Map(reply.data.results.map((r) => [r.mutation_id, r]));
      const again: T[] = [];
      for (const item of left) {
        const result = byId.get(item.mutation_id);
        if (result && result.status !== "TRY_AGAIN") results.push(result);
        else if (item.direct_at === undefined) results.push(result ?? later(item, "server_error"));
        else again.push(item);
      }
      left = again;
      detail = "server_error";
    } else {
      detail = reply.error || "Network error";
      // Only what somebody is waiting for is worth trying again at once.
      if (left.every((item) => item.direct_at === undefined)) break;
    }
  }
  for (const item of left) answer(item, NOT_REACHED, detail);
  return { results, signInAgain: false, notReached };
}
