"use client";

import * as React from "react";

import { useAuth } from "@/components/domain/auth-provider";
import {
  loadPublicOfflineSheet,
  sheetCacheKey,
  toPublicOfflineSnapshot,
} from "@/lib/events/participant-sheet-data";
import { peopleFromRows, type SheetPerson } from "@/lib/events/participant-people";
import { fetchParticipantSheet, type ParticipantSheetResponse } from "@/lib/events/sheet-api";
import { setMeta } from "@/lib/offline/sync-client";

export type ListState = "loading" | "ready" | "offline" | "error";

/** Everybody who takes part, by person: from the server, else the public copy on this phone. */
export function useParticipantList(slug: string) {
  const { session } = useAuth();
  const signedIn = session.authenticated;
  const [data, setData] = React.useState<ParticipantSheetResponse | null>(null);
  const [state, setState] = React.useState<ListState>("loading");
  const [tick, setTick] = React.useState(0);

  React.useEffect(() => {
    let active = true;
    void (async () => {
      const res = await fetchParticipantSheet(slug).catch(() => null);
      if (!active) return;
      if (res?.ok && res.data) {
        setData(res.data);
        setState("ready");
        void setMeta(sheetCacheKey(slug), toPublicOfflineSnapshot(res.data)).catch(() => {});
        return;
      }
      const kept =
        !res || res.status === 0 || res.status >= 500 ? await loadPublicOfflineSheet(slug).catch(() => null) : null;
      if (!active) return;
      if (kept) setData(kept);
      setState(kept ? "offline" : "error");
    })();
    return () => {
      active = false;
    };
    // The answer says which person is the visitor, so it is asked again after signing in or out.
  }, [slug, signedIn, tick]);

  const people: SheetPerson[] = React.useMemo(() => peopleFromRows(data?.rows ?? []), [data]);
  const reload = React.useCallback(() => {
    setState("loading");
    setTick((n) => n + 1);
  }, []);
  return { data, people, state, reload };
}
