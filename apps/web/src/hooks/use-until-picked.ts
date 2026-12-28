"use client";

import { useEffect, useRef } from "react";

import { useSync } from "@/components/domain/sync-provider";

const LOOK_AGAIN_MS = 15_000;
/** After five minutes nobody is picking players just now. A look at the phone again asks anew. */
const MOST_LOOKS = 20;

/**
 * The playing XI is often picked on another phone, while the page of the scorer is already open. As long
 * as it is `missing` here, `look` runs after each download, and for some minutes every 15 seconds.
 */
export function useUntilPicked(missing: boolean, look: () => void): void {
  const { lastSyncedAt } = useSync();
  const latest = useRef(look);
  useEffect(() => {
    latest.current = look;
  });
  useEffect(() => {
    if (missing && lastSyncedAt) latest.current();
  }, [missing, lastSyncedAt]);
  useEffect(() => {
    if (!missing) return;
    let looks = 0;
    const timer = window.setInterval(() => {
      if (document.visibilityState !== "visible" || !navigator.onLine) return;
      latest.current();
      looks += 1;
      if (looks === MOST_LOOKS) window.clearInterval(timer);
    }, LOOK_AGAIN_MS);
    return () => window.clearInterval(timer);
  }, [missing]);
}
