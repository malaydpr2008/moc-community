/** "Make Available Offline" festival bundle downloader & SyncDrawer cache manager. */

import { fetchOfflineBundle } from "@/lib/events/api";
import {
  localDb,
  type LocalCategoryRecord,
  type LocalFestivalRecord,
  type LocalJudgeScoreRecord,
  type LocalMatchRecord,
  type LocalModuleRecord,
  type LocalPerformanceRecord,
  type LocalRegistrationRecord,
} from "@/lib/offline/db";
import {
  getMeta,
  hydratePodiumCacheSafely,
  putListedMatches,
  setMeta,
} from "@/lib/offline/sync-client";

export interface OfflineFestivalMeta {
  festival_id: string;
  slug: string;
  title: string;
  title_hi?: string;
  downloaded_at: string;
  modules_count: number;
  matches_count: number;
}

const META_KEY = "offline_festivals";

export async function listOfflineFestivals(): Promise<OfflineFestivalMeta[]> {
  const map = await getMeta<Record<string, OfflineFestivalMeta>>(META_KEY, {});
  return Object.values(map).sort((a, b) => b.downloaded_at.localeCompare(a.downloaded_at));
}

export async function isFestivalAvailableOffline(slug: string): Promise<OfflineFestivalMeta | null> {
  const map = await getMeta<Record<string, OfflineFestivalMeta>>(META_KEY, {});
  return map[slug] ?? null;
}

export async function downloadFestivalOffline(slug: string): Promise<OfflineFestivalMeta | null> {
  const res = await fetchOfflineBundle(slug);
  if (!res.ok || !res.data) return null;

  const bundle = res.data;
  const festival = bundle.festival as unknown as LocalFestivalRecord;
  const modules = bundle.modules as unknown as LocalModuleRecord[];
  const categories = bundle.categories as unknown as LocalCategoryRecord[];
  const registrations = bundle.registrations as unknown as LocalRegistrationRecord[];
  const matches = bundle.matches as unknown as LocalMatchRecord[];
  const performances = (bundle.performances || []) as unknown as LocalPerformanceRecord[];
  const judgeScores = (bundle.judge_scores || []) as unknown as LocalJudgeScoreRecord[];
  const rawBundle = bundle as unknown as {
    podium_heats?: Array<Record<string, unknown>>;
    category_podiums?: Array<Record<string, unknown>>;
  };
  const podiumHeats = rawBundle.podium_heats || [];
  const categoryPodiums = rawBundle.category_podiums || [];

  await localDb.transaction(
    "rw",
    [
      localDb.festivals,
      localDb.modules,
      localDb.categories,
      localDb.registrations,
      localDb.matches,
      localDb.performances,
      localDb.judge_scores,
    ],
    async () => {
      await localDb.festivals.put(festival);
      if (modules.length) await localDb.modules.bulkPut(modules);
      if (categories.length) await localDb.categories.bulkPut(categories);
      if (registrations.length) await localDb.registrations.bulkPut(registrations);
      if (matches.length) await putListedMatches(matches);
      if (performances.length) await localDb.performances.bulkPut(performances);
      if (judgeScores.length) await localDb.judge_scores.bulkPut(judgeScores);
    },
  );

  if (podiumHeats.length || categoryPodiums.length) {
    await hydratePodiumCacheSafely({ podiumHeats, categoryPodiums });
  }

  const metaEntry: OfflineFestivalMeta = {
    festival_id: festival.id,
    slug: festival.slug,
    title: festival.title,
    title_hi: festival.title_hi,
    downloaded_at: bundle.downloaded_at,
    modules_count: modules.length,
    matches_count: matches.length,
  };

  const existingMap = await getMeta<Record<string, OfflineFestivalMeta>>(META_KEY, {});
  existingMap[festival.slug] = metaEntry;
  await setMeta(META_KEY, existingMap);

  return metaEntry;
}

export async function removeOfflineFestival(slug: string): Promise<void> {
  const existingMap = await getMeta<Record<string, OfflineFestivalMeta>>(META_KEY, {});
  const entry = existingMap[slug];
  if (entry) {
    const mods = await localDb.modules.where("festival_id").equals(entry.festival_id).toArray();
    const modIds = mods.map((m) => m.id);
    const cats = modIds.length
      ? await localDb.categories.where("module_id").anyOf(modIds).toArray()
      : [];
    const catIds = cats.map((c) => c.id);

    await localDb.transaction(
      "rw",
      [
        localDb.festivals,
        localDb.modules,
        localDb.categories,
        localDb.registrations,
        localDb.matches,
        localDb.performances,
        localDb.judge_scores,
      ],
      async () => {
        await localDb.festivals.delete(entry.festival_id);
        if (modIds.length) await localDb.modules.bulkDelete(modIds);
        if (catIds.length) {
          await localDb.categories.bulkDelete(catIds);
          await localDb.registrations.where("category_id").anyOf(catIds).delete();
          await localDb.matches.where("category_id").anyOf(catIds).delete();
          await localDb.performances.where("category_id").anyOf(catIds).delete();
          await localDb.judge_scores.where("category_id").anyOf(catIds).delete();
        }
      },
    );
    delete existingMap[slug];
    await setMeta(META_KEY, existingMap);
  }
}
