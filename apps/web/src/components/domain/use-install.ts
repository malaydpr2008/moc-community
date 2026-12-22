"use client";

import * as React from "react";

interface BeforeInstallPromptEvent extends Event {
  prompt: () => Promise<void>;
  userChoice: Promise<{ outcome: "accepted" | "dismissed" }>;
}

// The browser offers the installation once, perhaps before a button is on the screen, so it is kept here.
let offer: BeforeInstallPromptEvent | null = null;
let done = false;
const listeners = new Set<() => void>();
const tell = () => listeners.forEach((fn) => fn());

if (typeof window !== "undefined") {
  window.addEventListener("beforeinstallprompt", (e) => {
    e.preventDefault();
    offer = e as BeforeInstallPromptEvent;
    tell();
  });
  window.addEventListener("appinstalled", () => {
    done = true;
    offer = null;
    tell();
  });
}

/** Installing the site as an app: with one tap where the browser allows it, else with a short explanation. */
export function useInstall() {
  const [, refresh] = React.useReducer((n: number) => n + 1, 0);
  const [device, setDevice] = React.useState({ installed: false, isIos: false });

  React.useEffect(() => {
    const nav = window.navigator as Navigator & { standalone?: boolean };
    setDevice({
      installed: window.matchMedia("(display-mode: standalone)").matches || Boolean(nav.standalone),
      // An iPad calls itself a Mac, but a Mac has no touch screen.
      isIos: /iphone|ipad|ipod/i.test(nav.userAgent) || (/macintosh/i.test(nav.userAgent) && nav.maxTouchPoints > 1),
    });
    listeners.add(refresh);
    return () => {
      listeners.delete(refresh);
    };
  }, []);

  const install = React.useCallback(async () => {
    if (!offer) return;
    const current = offer;
    await current.prompt();
    await current.userChoice;
    offer = null;
    tell();
  }, []);

  return { installed: device.installed || done, isIos: device.isIos, canInstall: offer !== null, install };
}
