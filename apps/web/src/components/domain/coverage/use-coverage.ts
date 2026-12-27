"use client";

import type { Coverage, CoverageCard, NewsPost } from "@moc-community/api-client";
import * as React from "react";

import { orOffline } from "@/lib/connection";
import { AWAY_MS, CARDS, leaveOut, limitFor, newsKey, olderIn, settle } from "@/lib/events/coverage";
import { fetchCoverage } from "@/lib/events/coverage-api";
import { remembered } from "@/lib/events/remembered";

const AGAIN_MS = 30_000;
const TICK_MS = 15_000;
/** The server keeps its answer for some seconds, so it can still name what was just taken away here. */
const GONE_MS = 60_000;

interface State {
  day: string | null;
  earlier: string | null;
  /** What stands on the screen. */
  cards: CoverageCard[];
  /** The story that a site admin keeps on top. It is not in the list again. */
  pinned: NewsPost | null;
  /** The last answer of the server, with what is new. */
  latest: Coverage | null;
}

/** The list as somebody left it to open a match: the way back leads to the same place in it. */
const kept = remembered<{ state: State; now: number }>();
const gone = new Map<string, number>();
const NOTHING: ReadonlySet<string> = new Set();

/** Reported or taken off by this person: it must not come back with an answer that is a little old. */
export const hidePhoto = (photo: string) => void gone.set(photo, Date.now() + GONE_MS);
export const hiddenPhotos = () => new Set([...gone].filter(([, until]) => until > Date.now()).map(([id]) => id));

/** Without what stands elsewhere on the page. */
function rest(answer: Coverage, top: Iterable<string>): Coverage {
  const pinned = answer.pinned ? [newsKey(answer.pinned)] : [];
  return { ...answer, cards: leaveOut(answer.cards ?? [], new Set([...top, ...pinned])) };
}

function taken(answer: Coverage): State {
  return {
    day: answer.day ?? null,
    earlier: answer.earlier ?? null,
    cards: (answer.cards ?? []).slice(0, CARDS),
    pinned: answer.pinned ?? null,
    latest: answer,
  };
}

function joined(state: State, answer: Coverage): State {
  const pinned = answer.pinned ?? null;
  if ((answer.day ?? null) !== state.day) return { ...state, pinned, latest: answer };
  const cards = settle(state.cards, answer);
  return cards.length ? { ...state, earlier: answer.earlier ?? null, cards, pinned, latest: answer } : taken(answer);
}

/** With the next cards below. */
const grown = (state: State): State => ({
  ...state,
  cards: [...state.cards, ...olderIn(state.cards, state.latest).slice(0, CARDS)],
});

const EMPTY: State = { day: null, earlier: null, cards: [], pinned: null, latest: null };

/** Where a list stands. */
export interface CoveragePlace {
  /** What the page shows on top, as a key for what is remembered of it. Empty on the front page. */
  page?: string;
  /** The ids of what stands there. The list does not show them again. */
  top?: ReadonlySet<string>;
}

/**
 * The cards of the newest event day, or of `day`. It asks again while somebody looks. What is gone leaves the
 * screen at once, and what is new waits for a tap (`take`). `begin`: the time on the first picture.
 */
export function useCoverage(
  slug: string,
  { first = null, day, begin, page = "", top = NOTHING }: { first?: Coverage | null; day?: string; begin: number } & CoveragePlace,
) {
  const key = [slug, page, day ?? ""].join("|");
  const [old] = React.useState(() => kept.get(key));
  const [state, setState] = React.useState<State>(
    () => old?.state ?? (first ? taken(rest(first, top)) : EMPTY),
  );
  // The time of the server: the clock of a phone may be wrong.
  const [now, setNow] = React.useState(old?.now ?? begin);
  const [failed, setFailed] = React.useState(false);
  /** Counts how often the newest list was put on the screen as a whole. */
  const [renewed, setRenewed] = React.useState(0);
  const listRef = React.useRef<HTMLDivElement>(null);
  const stateRef = React.useRef(state);
  const topRef = React.useRef(top);
  const skew = React.useRef(0);
  const turns = React.useRef(0);
  const begun = React.useRef(Boolean(old));

  React.useEffect(() => {
    stateRef.current = state;
    topRef.current = top;
  }, [state, top]);

  const load = React.useCallback(
    async (anew = false) => {
      const turn = ++turns.current;
      const { cards, latest } = stateRef.current;
      const limit = anew ? 2 * CARDS : Math.max(2 * CARDS, limitFor(cards, latest));
      const res = await orOffline(fetchCoverage(slug, { day, limit, v: latest?.version }));
      if (turn !== turns.current) return;
      setFailed(!res.ok);
      if (!res.ok || !res.data) return;
      // Whoever has not begun to read gets the newest at once, and nothing moves for them later.
      const reading = window.scrollY > 0 && (listRef.current?.getBoundingClientRect().top ?? 0) < window.innerHeight / 2;
      const whole = anew || (!begun.current && !reading);
      begun.current = true;
      if (res.data.unchanged) {
        if (whole) setState((s) => (s.latest ? taken(s.latest) : s));
      } else {
        const answer = rest(res.data, [...topRef.current, ...hiddenPhotos()]);
        if (answer.generated_at) skew.current = Date.parse(answer.generated_at) - Date.now();
        setNow(Date.now() + skew.current);
        setState((s) => (whole || !s.cards.length ? taken(answer) : joined(s, answer)));
      }
      if (!anew) return;
      setRenewed((n) => n + 1);
      window.scrollTo(0, 0);
    },
    [slug, day],
  );

  React.useEffect(() => {
    let hidden = 0;
    const again = () => {
      if (document.visibilityState !== "visible") {
        hidden = Date.now();
        return;
      }
      void load(!day && hidden > 0 && Date.now() - hidden >= AWAY_MS);
      hidden = 0;
    };
    const ask = () => document.visibilityState === "visible" && void load();
    ask();
    const timer = setInterval(ask, AGAIN_MS);
    const tick = setInterval(() => setNow(Date.now() + skew.current), TICK_MS);
    document.addEventListener("visibilitychange", again);
    window.addEventListener("online", ask);
    return () => {
      turns.current += 1; // An answer that is still on its way comes too late.
      clearInterval(timer);
      clearInterval(tick);
      document.removeEventListener("visibilitychange", again);
      window.removeEventListener("online", ask);
      kept.set(key, { state: stateRef.current, now: Date.now() + skew.current });
    };
  }, [load, key, day]);

  const { cards, latest } = state;
  const older = React.useMemo(() => olderIn(cards, latest), [cards, latest]);

  /** The tap on "1 new photo": the newest list, from its start. */
  const take = React.useCallback(() => {
    setState((s) => (s.latest ? taken(s.latest) : s));
    setRenewed((n) => n + 1);
  }, []);

  /** The next cards. They are here already, and those after them are asked for at once. */
  const showMore = React.useCallback(() => {
    setState(grown);
    stateRef.current = grown(stateRef.current); // The next request counts them already.
    if (stateRef.current.latest?.more) void load();
  }, [load]);

  /** Reported or taken off by this person. */
  const hide = React.useCallback((photo: string) => {
    hidePhoto(photo);
    const ids = hiddenPhotos();
    setState((s) => ({
      ...s,
      cards: leaveOut(s.cards, ids),
      latest: s.latest && { ...s.latest, version: "", cards: leaveOut(s.latest.cards ?? [], ids) },
    }));
  }, []);

  return {
    ...state,
    now,
    failed,
    renewed,
    listRef,
    more: older.length > 0 || (Boolean(latest?.more) && (latest?.day ?? null) === state.day),
    /** Nobody has answered yet. */
    waiting: latest === null,
    take,
    showMore,
    hide,
    refresh: React.useCallback(() => void load(), [load]),
  };
}
