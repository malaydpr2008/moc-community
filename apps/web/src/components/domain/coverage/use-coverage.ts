"use client";

import type { Coverage, CoverageCard } from "@moc-community/api-client";
import * as React from "react";

import { orOffline } from "@/lib/connection";
import { AWAY_MS, CARDS, limitFor, olderIn, settle, withoutPhotos } from "@/lib/events/coverage";
import { fetchCoverage } from "@/lib/events/coverage-api";

const AGAIN_MS = 30_000;
const TICK_MS = 15_000;
/** The server keeps its answer for some seconds, so it can still name what was just taken away here. */
const GONE_MS = 60_000;

interface State {
  day: string | null;
  earlier: string | null;
  /** What stands on the screen. */
  cards: CoverageCard[];
  /** The last answer of the server, with what is new. */
  latest: Coverage | null;
}

/** The list as somebody left it to open a match: the way back leads to the same place in it. */
const kept = new Map<string, { state: State; now: number; at: number }>();
const gone = new Map<string, number>();

const goneNow = () => new Set([...gone].filter(([, until]) => until > Date.now()).map(([id]) => id));

function taken(answer: Coverage): State {
  return { day: answer.day ?? null, earlier: answer.earlier ?? null, cards: (answer.cards ?? []).slice(0, CARDS), latest: answer };
}

function joined(state: State, answer: Coverage): State {
  if ((answer.day ?? null) !== state.day) return { ...state, latest: answer };
  const cards = settle(state.cards, answer);
  return cards.length ? { ...state, earlier: answer.earlier ?? null, cards, latest: answer } : taken(answer);
}

/** With the next cards below. */
const grown = (state: State): State => ({
  ...state,
  cards: [...state.cards, ...olderIn(state.cards, state.latest).slice(0, CARDS)],
});

const EMPTY: State = { day: null, earlier: null, cards: [], latest: null };

/**
 * The cards of the newest event day, or of `day`. It asks again while somebody looks. What is gone leaves the
 * screen at once, and what is new waits for a tap (`take`). `begin`: the time on the first picture.
 */
export function useCoverage(slug: string, { first = null, day, begin }: { first?: Coverage | null; day?: string; begin: number }) {
  const key = `${slug}|${day ?? ""}`;
  const [old] = React.useState(() => {
    const found = kept.get(key);
    return found && Date.now() - found.at < AWAY_MS ? found : null;
  });
  const [state, setState] = React.useState<State>(() => old?.state ?? (first ? taken(first) : EMPTY));
  // The time of the server: the clock of a phone may be wrong.
  const [now, setNow] = React.useState(old?.now ?? begin);
  const [failed, setFailed] = React.useState(false);
  /** Counts how often the newest list was put on the screen as a whole. */
  const [renewed, setRenewed] = React.useState(0);
  const listRef = React.useRef<HTMLDivElement>(null);
  const stateRef = React.useRef(state);
  const skew = React.useRef(0);
  const turns = React.useRef(0);
  const begun = React.useRef(Boolean(old));

  React.useEffect(() => {
    stateRef.current = state;
  }, [state]);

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
        const answer = { ...res.data, cards: withoutPhotos(res.data.cards ?? [], goneNow()) };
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
      kept.set(key, { state: stateRef.current, now: Date.now() + skew.current, at: Date.now() });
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
    gone.set(photo, Date.now() + GONE_MS);
    const ids = goneNow();
    setState((s) => ({
      ...s,
      cards: withoutPhotos(s.cards, ids),
      latest: s.latest && { ...s.latest, version: "", cards: withoutPhotos(s.latest.cards ?? [], ids) },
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
