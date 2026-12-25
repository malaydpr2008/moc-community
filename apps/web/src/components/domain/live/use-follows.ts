"use client";

import * as React from "react";
import type { LiveItem } from "@moc-community/api-client";

import { ALERTS_KEY, FOLLOWS_KEY, MATCHES_KEY, alertSupport, keyBytes, parseIds, toggleId, type AlertSupport } from "@/lib/alerts";
import { changeFollows, fetchFollows, fetchPushKey, subscribePush, unsubscribePush } from "@/lib/events/api";

/**
 * Follows for one event, shared by every star on the page (spec 019, Part C).
 * Signed-in members' follows are saved on the server (device follows are merged on sign-in);
 * visitors' follows stay on the device. Members' own entries always count.
 */
type FollowsState = {
  loaded: boolean;
  signedIn: boolean;
  followed: string[];
  own: string[];
  /** Matches to hear of when they go live. */
  matches: string[];
  items: LiveItem[];
};

const EMPTY: FollowsState = { loaded: false, signedIn: false, followed: [], own: [], matches: [], items: [] };

function storage(): Storage | null {
  try {
    return typeof window === "undefined" ? null : window.localStorage;
  } catch {
    return null;
  }
}

function deviceIds(slug: string): string[] {
  return parseIds(storage()?.getItem(FOLLOWS_KEY(slug)));
}

function deviceMatches(slug: string): string[] {
  return parseIds(storage()?.getItem(MATCHES_KEY(slug)));
}

function keep(key: string, ids: string[]) {
  const store = storage();
  if (!store) return;
  if (ids.length) store.setItem(key, JSON.stringify(ids));
  else store.removeItem(key);
}

const saveDeviceIds = (slug: string, ids: string[]) => keep(FOLLOWS_KEY(slug), ids);
const saveDeviceMatches = (slug: string, ids: string[]) => keep(MATCHES_KEY(slug), ids);

class FollowsStore {
  state: FollowsState = EMPTY;
  private listeners = new Set<() => void>();
  private loading: Promise<void> | null = null;

  constructor(private slug: string) {}

  subscribe = (listener: () => void) => {
    this.listeners.add(listener);
    return () => this.listeners.delete(listener);
  };

  getSnapshot = () => this.state;

  private set(next: FollowsState) {
    this.state = next;
    this.listeners.forEach((l) => l());
  }

  private apply(data: { signed_in: boolean; followed: string[]; own: string[]; matches: string[]; items: LiveItem[] }) {
    const { signed_in: signedIn, followed, own, matches, items } = data;
    this.set({ loaded: true, signedIn, followed, own, matches, items });
  }

  load(force = false): Promise<void> {
    if (this.loading && !force) return this.loading;
    this.loading = (async () => {
      const local = deviceIds(this.slug);
      const waits = deviceMatches(this.slug);
      const res = await fetchFollows(this.slug, local, waits).catch(() => null);
      if (!res?.ok || !res.data) {
        this.set({
          ...this.state,
          loaded: true,
          followed: Array.from(new Set([...this.state.followed, ...local])),
          matches: Array.from(new Set([...this.state.matches, ...waits])),
        });
        return;
      }
      if (res.data.signed_in && (local.length || waits.length)) {
        // Signed in now: move the device's follows to the member's saved list.
        const merged = await changeFollows(this.slug, { add: local, add_matches: waits });
        if (merged.ok && merged.data) {
          saveDeviceIds(this.slug, []);
          saveDeviceMatches(this.slug, []);
          this.apply(merged.data);
          return;
        }
      }
      this.apply(res.data);
    })();
    return this.loading;
  }

  async toggle(id: string) {
    const following = this.state.followed.includes(id);
    // Show the change at once; the server reply then settles it.
    this.set({ ...this.state, followed: toggleId(this.state.followed, id) });
    if (this.state.signedIn) {
      const res = await changeFollows(this.slug, following ? { remove: [id] } : { add: [id] });
      if (res.ok && res.data) this.apply(res.data);
    } else {
      saveDeviceIds(this.slug, toggleId(deviceIds(this.slug), id));
      await this.load(true);
    }
    void syncAlerts(this.slug, this.state.signedIn ? [] : deviceIds(this.slug));
  }

  /** The alert of one match. False: it could not be saved, and nothing changed. */
  async toggleMatch(id: string): Promise<boolean> {
    const before = this.state;
    const waits = before.matches.includes(id);
    this.set({ ...before, matches: toggleId(before.matches, id) });
    if (before.signedIn) {
      const res = await changeFollows(this.slug, waits ? { remove_matches: [id] } : { add_matches: [id] }).catch(() => null);
      if (!res?.ok || !res.data) {
        this.set({ ...this.state, matches: before.matches });
        return false;
      }
      this.apply(res.data);
    } else {
      saveDeviceMatches(this.slug, toggleId(deviceMatches(this.slug), id));
    }
    await syncAlerts(this.slug, before.signedIn ? [] : deviceIds(this.slug)).catch(() => {});
    return true;
  }
}

const stores = new Map<string, FollowsStore>();

function storeFor(slug: string): FollowsStore {
  let store = stores.get(slug);
  if (!store) {
    store = new FollowsStore(slug);
    stores.set(slug, store);
  }
  return store;
}

/** Whether this device follows somebody without being signed in. */
export const followsHere = (slug: string): boolean => deviceIds(slug).length > 0;

/** `ask`: false while there is surely nothing to ask for, so that a visitor sends no needless request. */
export function useFollows(slug: string, ask = true) {
  const store = storeFor(slug);
  const state = React.useSyncExternalStore(store.subscribe, store.getSnapshot, () => EMPTY);
  React.useEffect(() => {
    if (ask) void store.load();
  }, [store, ask]);
  return {
    ...state,
    isFollowed: (id: string) => state.followed.includes(id),
    isOwn: (id: string) => state.own.includes(id),
    toggle: (id: string) => void store.toggle(id),
    toggleMatch: (id: string) => store.toggleMatch(id),
    reload: () => void store.load(true),
  };
}

export type Follows = ReturnType<typeof useFollows>;

// --- phone alerts --------------------------------------------------------------------------------

export function currentAlertSupport(): AlertSupport {
  if (typeof window === "undefined") return "unsupported";
  const nav = navigator as Navigator & { standalone?: boolean };
  return alertSupport({
    userAgent: nav.userAgent,
    maxTouchPoints: nav.maxTouchPoints ?? 0,
    standalone: Boolean(nav.standalone) || window.matchMedia?.("(display-mode: standalone)").matches,
    hasPush: "serviceWorker" in navigator && "PushManager" in window && "Notification" in window,
  });
}

export function alertsWanted(slug: string): boolean {
  return storage()?.getItem(ALERTS_KEY(slug)) === "1";
}

async function registration(): Promise<ServiceWorkerRegistration | null> {
  if (!("serviceWorker" in navigator)) return null;
  const existing = await navigator.serviceWorker.getRegistration();
  if (!existing) return null;
  return navigator.serviceWorker.ready;
}

function locale(): "en" | "hi" {
  return document.documentElement.lang === "hi" ? "hi" : "en";
}

export type TurnOnResult = "on" | "denied" | "unavailable" | "failed";

/** Ask permission, subscribe this browser and register it for the event. */
export async function turnAlertsOn(slug: string): Promise<TurnOnResult> {
  const key = await fetchPushKey();
  if (!key.ok || !key.data?.enabled || !key.data.public_key) return "unavailable";
  const permission = await Notification.requestPermission();
  if (permission !== "granted") return "denied";
  const reg = await registration();
  if (!reg) return "unavailable";
  try {
    const sub =
      (await reg.pushManager.getSubscription()) ??
      (await reg.pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: keyBytes(key.data.public_key) }));
    const ok = await sendSubscription(slug, sub, deviceIds(slug));
    if (!ok) return "failed";
    storage()?.setItem(ALERTS_KEY(slug), "1");
    return "on";
  } catch {
    return "failed";
  }
}

async function sendSubscription(slug: string, sub: PushSubscription, follows: string[]): Promise<boolean> {
  const json = sub.toJSON();
  if (!json.endpoint || !json.keys?.p256dh || !json.keys?.auth) return false;
  const res = await subscribePush({
    festival: slug,
    endpoint: json.endpoint,
    keys: { p256dh: json.keys.p256dh, auth: json.keys.auth },
    language: locale(),
    follows,
    matches: deviceMatches(slug),
  });
  return res.ok;
}

/** Keep the server's copy of this device's follows (and language) current while alerts are on. */
export async function syncAlerts(slug: string, follows: string[]) {
  if (!alertsWanted(slug) || Notification.permission !== "granted") return;
  const sub = await (await registration())?.pushManager.getSubscription();
  if (sub) await sendSubscription(slug, sub, follows);
}

/** Alerts may have been switched on before the person signed in: tell the server whose phone this is. */
export async function refreshAlerts(slug: string) {
  await syncAlerts(slug, deviceIds(slug)).catch(() => {});
}

/** Stop alerts for this event; the browser subscription goes too when no other event uses it. */
export async function turnAlertsOff(slug: string) {
  storage()?.removeItem(ALERTS_KEY(slug));
  const sub = await (await registration())?.pushManager.getSubscription();
  if (!sub) return;
  await unsubscribePush({ festival: slug, endpoint: sub.endpoint });
  const store = storage();
  const others = store ? Object.keys(store).some((k) => k.startsWith("moc:alerts:")) : true;
  if (!others) await sub.unsubscribe();
}
