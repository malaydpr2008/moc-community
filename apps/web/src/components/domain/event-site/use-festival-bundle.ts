"use client";

import * as React from "react";
import type { OfflineBundle } from "@moc-community/api-client";

import { fetchOfflineBundle } from "@/lib/events/api";
import { localDb } from "@/lib/offline/db";

export type FestivalBundle = Pick<
  OfflineBundle,
  "festival" | "modules" | "categories" | "matches" | "performances"
>;

async function fromDevice(slug: string): Promise<FestivalBundle | null> {
  const festival = await localDb.festivals.where("slug").equals(slug).first();
  if (!festival) return null;
  const modules = await localDb.modules.where("festival_id").equals(festival.id).toArray();
  const categories = await localDb.categories
    .where("module_id")
    .anyOf(modules.map((m) => m.id))
    .toArray();
  const categoryIds = categories.map((c) => c.id);
  const [matches, performances] = await Promise.all([
    localDb.matches.where("category_id").anyOf(categoryIds).toArray(),
    localDb.performances.where("category_id").anyOf(categoryIds).toArray(),
  ]);
  return {
    festival,
    modules,
    categories,
    matches,
    performances,
  } as unknown as FestivalBundle;
}

/** The event's activities, groups, matches and performances: live from the server, else from this device. */
export function useFestivalBundle(slug: string, refreshMs = 30_000) {
  const [bundle, setBundle] = React.useState<FestivalBundle | null>(null);
  const [loading, setLoading] = React.useState(true);

  const [tick, setTick] = React.useState(0);
  const reload = React.useCallback(() => setTick((n) => n + 1), []);

  React.useEffect(() => {
    let active = true;
    const load = async () => {
      try {
        const res = await fetchOfflineBundle(slug);
        if (res.ok && res.data) {
          if (active) setBundle(res.data);
          return;
        }
      } catch {
        // offline: fall through to what this device has
      }
      const cached = await fromDevice(slug).catch(() => null);
      if (active && cached) setBundle((prev) => prev ?? cached);
    };
    void load().finally(() => active && setLoading(false));
    const timer = window.setInterval(() => {
      if (document.visibilityState === "visible") void load();
    }, refreshMs);
    return () => {
      active = false;
      window.clearInterval(timer);
    };
  }, [slug, refreshMs, tick]);

  return { bundle, loading, reload };
}

export function scoreSummary(payload: unknown): string {
  if (payload && typeof payload === "object" && "summary" in payload) {
    return String((payload as { summary: unknown }).summary ?? "");
  }
  return "";
}

export function isBye(payload: unknown): boolean {
  return Boolean(payload && typeof payload === "object" && "bye" in payload && (payload as { bye: unknown }).bye);
}
