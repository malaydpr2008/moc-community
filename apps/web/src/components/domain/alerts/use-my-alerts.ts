"use client";

import type { MyAlert } from "@moc-community/api-client";
import * as React from "react";

import { useAuth } from "@/components/domain/auth-provider";
import { readSeen, seenKey, unseen, withSeen } from "@/lib/my-alerts";
import { orOffline } from "@/lib/connection";
import { fetchMyAlerts } from "@/lib/events/alerts-api";

const FIRST_AGAIN_S = 90;

/** What concerns the signed-in person now. Visitors ask for nothing. */
export function useMyAlerts() {
  const { session, isLoading } = useAuth();
  const me = !isLoading && session.authenticated ? String(session.profile?.id ?? "") : "";
  const [items, setItems] = React.useState<MyAlert[] | null>(null);
  const [offline, setOffline] = React.useState(false);
  const [seen, setSeen] = React.useState<string[]>([]);
  const again = React.useRef(FIRST_AGAIN_S);

  const load = React.useCallback(async () => {
    if (!me) return;
    const res = await orOffline(fetchMyAlerts());
    setOffline(res.status === 0);
    // Without internet the last lines stay: a match can be scored offline too.
    if (res.ok && res.data) {
      again.current = res.data.again_in;
      setItems(res.data.items);
    }
  }, [me]);

  React.useEffect(() => {
    setItems(null);
    if (!me) return;
    try {
      setSeen(readSeen(window.localStorage.getItem(seenKey(me))));
    } catch {
      setSeen([]);
    }
    let timer: ReturnType<typeof setTimeout>;
    let here = true;
    const round = async () => {
      if (document.visibilityState === "visible") await load();
      if (here) timer = setTimeout(() => void round(), again.current * 1000);
    };
    void round();
    const now = () => {
      if (document.visibilityState === "visible") void load();
    };
    // A phone alert that arrives while the site is open brings the line at once.
    const told = (event: MessageEvent) => {
      if ((event.data as { type?: string } | null)?.type === "alert") now();
    };
    document.addEventListener("visibilitychange", now);
    window.addEventListener("online", now);
    navigator.serviceWorker?.addEventListener("message", told);
    return () => {
      here = false;
      clearTimeout(timer);
      document.removeEventListener("visibilitychange", now);
      window.removeEventListener("online", now);
      navigator.serviceWorker?.removeEventListener("message", told);
    };
  }, [me, load]);

  const markSeen = React.useCallback(() => {
    if (!me || !items) return;
    setSeen((old) => {
      const next = withSeen(old, items);
      try {
        window.localStorage.setItem(seenKey(me), JSON.stringify(next));
      } catch {
        // Private mode: the number only comes back on the next visit.
      }
      return next;
    });
  }, [me, items]);

  return { items, offline, count: unseen(items ?? [], seen), load, markSeen };
}

export type MyAlertsState = ReturnType<typeof useMyAlerts>;
