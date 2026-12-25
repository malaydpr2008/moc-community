"use client";

import * as React from "react";

import { Link, usePathname } from "@/i18n/routing";
import { scrollNow, walked } from "@/lib/way-back";

/** Only for this visit: after a reload the fixed address of the link counts. */
let trail: string[] = [];
const places = new Map<string, number>();
const WAIT_MS = 4_000;
const STEP_MS = 100;
const here = () => window.location.pathname + window.location.search;

/** Once in the frame of the site: remembers the pages, and the place in each when somebody comes back. */
export function useTrail() {
  const pathname = usePathname();
  const wanted = React.useRef<number | null>(null);
  const shown = React.useRef("");

  React.useEffect(() => {
    trail = walked(trail, pathname);
    shown.current = window.location.pathname;
    const goal = wanted.current;
    if (goal === null) return;
    const until = Date.now() + WAIT_MS;
    const stop = () => {
      wanted.current = null;
      clearInterval(timer);
      for (const kind of ["wheel", "touchstart", "keydown"]) window.removeEventListener(kind, stop);
    };
    const look = () => {
      const y = scrollNow(goal, document.documentElement.scrollHeight - window.innerHeight, Date.now() > until);
      if (y === null) return;
      window.scrollTo(0, y);
      stop();
    };
    const timer = setInterval(look, STEP_MS);
    // Whoever scrolls already is not moved any more.
    for (const kind of ["wheel", "touchstart", "keydown"]) window.addEventListener(kind, stop, { passive: true });
    return stop;
  }, [pathname]);

  React.useEffect(() => {
    const onScroll = () => {
      // While the page changes, the place belongs to neither of the two.
      if (wanted.current === null && window.location.pathname === shown.current) places.set(here(), window.scrollY);
    };
    const onBack = () => {
      if (window.location.pathname !== shown.current) wanted.current = places.get(here()) ?? null;
    };
    window.addEventListener("scroll", onScroll, { passive: true });
    window.addEventListener("popstate", onBack);
    return () => {
      window.removeEventListener("scroll", onScroll);
      window.removeEventListener("popstate", onBack);
    };
  }, []);
}

/** Back in the history to the page before. What was open over this page counts as this page. */
function goBack() {
  const from = window.location.pathname;
  let left = 10;
  const next = () => {
    if (window.location.pathname === from && left > 0) {
      left -= 1;
      window.history.back();
    } else window.removeEventListener("popstate", next);
  };
  window.addEventListener("popstate", next);
  window.history.back();
}

/** Leads to where somebody came from, with the same search and place in the list; else to `href`. */
export function BackLink({ href, onClick, ...rest }: React.ComponentProps<typeof Link>) {
  return (
    <Link
      href={href}
      {...rest}
      onClick={(e) => {
        onClick?.(e);
        if (e.defaultPrevented || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey || trail.length < 2) return;
        e.preventDefault();
        goBack();
      }}
    />
  );
}
