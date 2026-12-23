"use client";

import * as React from "react";

/**
 * Which page of Control is open: "", "early" or "result/<id>". It is kept behind the # of the address,
 * so that the phone's Back button closes it, and so that it also opens without internet.
 */
export function useView(): { name: string; id: string; open: (view: string) => void; swap: (view: string) => void; close: () => void } {
  const [view, setView] = React.useState("");

  React.useEffect(() => {
    const read = () => setView(decodeURIComponent(window.location.hash.slice(1)));
    read();
    window.addEventListener("hashchange", read);
    window.addEventListener("popstate", read);
    return () => {
      window.removeEventListener("hashchange", read);
      window.removeEventListener("popstate", read);
    };
  }, []);

  const open = React.useCallback((next: string) => {
    window.history.pushState(null, "", `#${next}`);
    setView(next);
    window.scrollTo(0, 0);
  }, []);

  /** Another page in the place of this one: Back does not return to a page whose work is done. */
  const swap = React.useCallback((next: string) => {
    window.history.replaceState(null, "", `#${next}`);
    setView(next);
    window.scrollTo(0, 0);
  }, []);

  const close = React.useCallback(() => {
    // Without a history entry of our own (a link from another page) only the address changes.
    window.history.replaceState(null, "", window.location.pathname + window.location.search);
    setView("");
    window.scrollTo(0, 0);
  }, []);

  const [name = "", id = ""] = view.split("/", 2);
  return { name, id, open, swap, close };
}
