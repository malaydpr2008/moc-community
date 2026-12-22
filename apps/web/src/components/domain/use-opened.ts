"use client";

import * as React from "react";

const CHANGED = "moc:opened";

function read(key: string): boolean {
  try {
    return window.localStorage.getItem(key) === "1";
  } catch {
    return false;
  }
}

/**
 * Whether a WhatsApp link was opened on this phone, and a way to note it. Only that it was opened:
 * the site cannot know whether the person followed or joined (spec 053 FR-006).
 */
export function useOpened(key: string): [boolean, () => void] {
  const subscribe = React.useCallback((changed: () => void) => {
    window.addEventListener(CHANGED, changed);
    window.addEventListener("storage", changed);
    return () => {
      window.removeEventListener(CHANGED, changed);
      window.removeEventListener("storage", changed);
    };
  }, []);
  const opened = React.useSyncExternalStore(
    subscribe,
    () => read(key),
    () => false,
  );
  const note = React.useCallback(() => {
    try {
      window.localStorage.setItem(key, "1");
    } catch {
      return; // Private mode: the large box simply stays.
    }
    window.dispatchEvent(new Event(CHANGED));
  }, [key]);
  return [opened, note];
}
