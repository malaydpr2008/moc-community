"use client";

import { useEffect, useRef } from "react";

/** Runs `action` each time the internet comes back while the page is open (the page itself is
 * not reloaded, so nothing half-typed is lost). */
export function useBackOnline(action: () => void | Promise<void>): void {
  const latest = useRef(action);
  useEffect(() => {
    latest.current = action;
  });
  useEffect(() => {
    const onOnline = () => void latest.current();
    window.addEventListener("online", onOnline);
    return () => window.removeEventListener("online", onOnline);
  }, []);
}
