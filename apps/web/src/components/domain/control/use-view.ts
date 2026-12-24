"use client";

import * as React from "react";

/**
 * Which page of Control is open: "", "early" or "result/<id>". It is kept behind the # of the address,
 * so that the phone's Back button closes it, and so that it also opens without internet.
 */
export interface View {
  name: string;
  id: string;
  open: (view: string) => void;
  swap: (view: string) => void;
  close: () => void;
}

/** `still`: the view lies over a page that must not move under it, such as the schedule. */
export function useView(still = false): View {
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
    if (!still) window.scrollTo(0, 0);
  }, [still]);

  /** Another page in the place of this one: Back does not return to a page whose work is done. */
  const swap = React.useCallback((next: string) => {
    window.history.replaceState(null, "", `#${next}`);
    setView(next);
    if (!still) window.scrollTo(0, 0);
  }, [still]);

  const close = React.useCallback(() => {
    // Without a history entry of our own (a link from another page) only the address changes.
    window.history.replaceState(null, "", window.location.pathname + window.location.search);
    setView("");
    if (!still) window.scrollTo(0, 0);
  }, [still]);

  const [name = "", id = ""] = view.split("/", 2);
  return { name, id, open, swap, close };
}
