"use client";

import * as React from "react";

import { useAuth } from "@/components/domain/auth-provider";
import { orOffline } from "@/lib/connection";
import { fetchMyScoring, fetchOpenScoring } from "@/lib/events/control-api";
import { scoringOfAdmin, scoringOfVolunteer, type ScoringNews } from "@/lib/events/scoring";
import { leadsEvent } from "@/lib/leads";

const AGAIN_MS = 15_000;

/**
 * Which matches of the schedule need a scorer (spec 058). It comes beside the public schedule and is never
 * kept on the phone: names are only for the admins. `asked`: somebody opened the list for volunteers, so
 * that the phones of all other members do not ask the server for it.
 */
export function useScoring(slug: string, festivalId: string | undefined, asked: boolean) {
  const { session, isLoading } = useAuth();
  const signedIn = !isLoading && session.authenticated;
  const admin = signedIn && Boolean(festivalId) && leadsEvent(session, festivalId);
  // Once opened it stays, so that the button does not go away under the finger.
  const [opened, setOpened] = React.useState(asked);
  if (asked && !opened) setOpened(true);
  const wanted = admin || (signedIn && opened && Boolean(festivalId));
  const [news, setNews] = React.useState<ScoringNews | null>(null);
  const [tick, setTick] = React.useState(0);
  const reload = React.useCallback(() => setTick((n) => n + 1), []);

  React.useEffect(() => {
    if (!wanted) return setNews(null);
    let active = true;
    const load = async () => {
      if (admin) {
        const res = await orOffline(fetchOpenScoring(slug));
        if (active && res.ok && res.data) setNews(scoringOfAdmin(res.data));
        // The right ended, or this admin only corrects now.
        else if (active && res.status === 403) setNews(null);
        return;
      }
      const res = await orOffline(fetchMyScoring(slug));
      if (active && res.ok && res.data) setNews(res.data.approved ? scoringOfVolunteer(res.data) : null);
    };
    const again = () => {
      if (document.visibilityState === "visible") void load();
    };
    void load();
    const timer = setInterval(again, AGAIN_MS);
    document.addEventListener("visibilitychange", again);
    return () => {
      active = false;
      clearInterval(timer);
      document.removeEventListener("visibilitychange", again);
    };
  }, [slug, admin, wanted, tick]);

  return { news, admin, signedIn, isLoading, reload };
}
