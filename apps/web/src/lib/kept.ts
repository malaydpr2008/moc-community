/**
 * Spec 078: a link in a large chat makes many phones ask for the same thing at once. It is made one time for all.
 * What Next.js keeps can be hours old for the first one who asks after a quiet time; this is never older than `ms`.
 * Tested in plain Node.
 */
interface Limits {
  /** So many answers stay in memory, the newest. */
  most: number;
  ms: number;
  /** Never more than so many are made together: the home server also has the scores to deliver. */
  atOnce?: number;
  now?: () => number;
}

export function keep<T>({ most, ms, atOnce = Infinity, now = Date.now }: Limits) {
  const kept = new Map<string, { until: number; answer: Promise<T> }>();
  const waiting: (() => void)[] = [];
  let running = 0;

  const inTurn = async (make: () => Promise<T>): Promise<T> => {
    if (running < atOnce) running += 1;
    else await new Promise<void>((go) => waiting.push(go));
    try {
      return await make();
    } finally {
      // The next one takes over this place.
      const next = waiting.shift();
      if (next) next();
      else running -= 1;
    }
  };

  return (key: string, make: () => Promise<T>): Promise<T> => {
    const at = now();
    for (const [name, { until }] of kept) if (until <= at) kept.delete(name);
    const found = kept.get(key);
    if (found) return found.answer;
    const answer = inTurn(make);
    kept.set(key, { until: at + ms, answer });
    // What went wrong, or is not there, is asked again by the next phone.
    const forget = () => void (kept.get(key)?.answer === answer && kept.delete(key));
    answer.then((what) => what === null && forget(), forget);
    for (const name of kept.keys()) if (kept.size > most) kept.delete(name);
    return answer;
  };
}
