"use client";

import { useTranslations } from "next-intl";
import * as React from "react";

import { BUTTON, LINE } from "@/components/domain/news/bits";
import { NOTHING_BOX } from "@/components/domain/site/plain-list";
import { LoadingBox } from "@/components/ui/loading-box";
import { orOffline } from "@/lib/connection";
import { cn } from "@/lib/utils";

/** "gone": the server does not have it, or not any more. "failed": there was no answer, and there is nothing to show. */
type State = "loading" | "here" | "gone" | "failed";

/**
 * One thing that somebody opened from a message. `first` came with the page and can be a little old, so the phone
 * asks at once, and again when somebody comes back to the page. `ask` must stay the same function.
 */
export function useFresh<T>(ask: () => Promise<{ ok: boolean; status: number; data: T | null }>, first: T | null, everyMs = 0) {
  const [data, setData] = React.useState(first);
  const [state, setState] = React.useState<State>(first ? "here" : "loading");
  const turn = React.useRef(0);

  /** False when there was no answer. */
  const load = React.useCallback(async () => {
    const mine = ++turn.current;
    const res = await orOffline(ask());
    const answered = res.ok || res.status === 404;
    if (mine !== turn.current) return answered;
    if (res.ok && res.data) {
      setData(res.data);
      setState("here");
    } else if (res.status === 404) setState("gone");
    else setState((now) => (now === "loading" ? "failed" : now));
    return answered;
  }, [ask]);

  React.useEffect(() => {
    const again = () => document.visibilityState === "visible" && void load();
    void load();
    const timer = everyMs ? setInterval(again, everyMs) : undefined;
    document.addEventListener("visibilitychange", again);
    window.addEventListener("online", again);
    return () => {
      clearInterval(timer);
      document.removeEventListener("visibilitychange", again);
      window.removeEventListener("online", again);
    };
  }, [load, everyMs]);

  return { data, state, load };
}

/** In the place of something that is not here. `gone`: the words for it. */
export function NotHere({ state, gone, again }: { state: State; gone: string; again: () => void }) {
  const t = useTranslations("coverage");
  if (state === "loading") return <LoadingBox className="h-72 rounded-xl bg-secondary" />;
  if (state !== "failed") return <h1 className={NOTHING_BOX}>{gone}</h1>;
  return (
    <div role="alert" className="space-y-3 rounded-xl bg-secondary p-5 text-[17px]">
      <p>{t("failed")}</p>
      <button type="button" onClick={again} className={cn(BUTTON, LINE, "w-full")}>
        {t("again")}
      </button>
    </div>
  );
}
