"use client";

import { useLocale, useTranslations } from "next-intl";
import { useEffect, useState } from "react";

import { fetchCasualMatches, fetchLibrary } from "@/lib/events/api";
import { type ActivityType, casualGames, readCasualList, saveCasualList } from "@/lib/library";
import { localDb, type LocalMatchRecord } from "@/lib/offline/db";
import { putListedMatches } from "@/lib/offline/sync-client";
import { sideIn } from "@/lib/draw";
import { pickField } from "@/lib/pick";

/** Recent friendly games, filtered by game (formerly the Casual page). */
export function RecentGamesClient() {
  const t = useTranslations("casual");
  const tEvents = useTranslations("events");
  const locale = useLocale();
  const [matches, setMatches] = useState<LocalMatchRecord[]>([]);
  const [selectedGame, setSelectedGame] = useState<string>("");
  const [loading, setLoading] = useState(true);
  const [games, setGames] = useState<ActivityType[]>([]);

  // Spec 011: the filter offers the library's games (kept for offline use).
  useEffect(() => {
    setGames(casualGames(readCasualList()));
    void fetchLibrary<ActivityType>("activities").then((res) => {
      if (!res.ok || !res.data) return;
      const list = casualGames(res.data);
      setGames(list);
      saveCasualList(list);
    });
  }, []);

  useEffect(() => {
    let active = true;
    async function load() {
      const cached = await localDb.matches
        .filter((m) => Boolean(m.is_casual))
        .toArray();
      if (active && cached.length > 0) {
        const filtered = selectedGame
          ? cached.filter((m) => m.module_slug === selectedGame)
          : cached;
        setMatches(filtered);
      }

      const res = await fetchCasualMatches(selectedGame || undefined);
      if (active && res.ok && res.data) {
        const list = res.data as unknown as LocalMatchRecord[];
        setMatches(list);
        if (list.length) await putListedMatches(list).catch(() => {});
      }
      if (active) setLoading(false);
    }
    void load();
    return () => {
      active = false;
    };
  }, [selectedGame]);

  return (
    <div className="space-y-6">
      <h2 className="font-heading text-[19px] font-bold lg:text-[22px]">{t("recentTitle")}</h2>

      {/* Game filter chips */}
      <div className="flex flex-wrap gap-2">
        <button
          type="button"
          onClick={() => setSelectedGame("")}
          className={`min-h-12 rounded-full px-4 text-base font-semibold ${
            selectedGame === ""
              ? "bg-primary text-primary-foreground"
              : "border border-input bg-background"
          }`}
        >
          {t("allGames")}
        </button>
        {games.map((preset) => {
          const slug = preset.slug;
          return (
            <button
              key={slug}
              type="button"
              onClick={() => setSelectedGame(slug)}
              className={`min-h-12 rounded-full px-4 text-base font-semibold ${
                selectedGame === slug
                  ? "bg-primary text-primary-foreground"
                  : "border border-input bg-background"
              }`}
            >
              {pickField(locale, preset, "name")}
            </button>
          );
        })}
      </div>

      {loading && matches.length === 0 ? (
        <div className="grid gap-4 md:grid-cols-2">
          {[1, 2].map((i) => (
            <div key={i} className="h-32 animate-pulse rounded-xl border border-border bg-card" />
          ))}
        </div>
      ) : matches.length === 0 ? (
        <div className="space-y-1 rounded-xl bg-secondary p-5">
          <p className="text-lg font-semibold">{t("emptyTitle")}</p>
          <p className="text-muted-foreground">{t("emptySubtitle")}</p>
        </div>
      ) : (
        <div className="divide-y divide-border">
          {matches.map((m) => {
            const summary = String(m.score_payload?.summary ?? "");
            return (
              <div key={m.id} className="py-3">
                <p className="text-muted-foreground">
                  {pickField(locale, m, "module_name") || t("casualBadge")}
                  {m.status === "COMPLETED" ? "" : `, ${tEvents(`matchStatus.${m.status}`)}`}
                </p>
                <div className="text-[17px] font-semibold">
                  <span className={m.winner_side === "A" ? "text-success dark:text-emerald-400" : ""}>
                    {sideIn(locale, m, "a")}
                  </span>{" "}
                  <span className="text-muted-foreground">vs</span>{" "}
                  <span className={m.winner_side === "B" ? "text-success dark:text-emerald-400" : ""}>
                    {sideIn(locale, m, "b")}
                  </span>
                </div>
                {summary && (
                  <div className="mt-1.5 text-base font-semibold text-muted-foreground tabular-nums">
                    {summary}
                  </div>
                )}
                {m.notes && (
                  <p className="mt-2 text-base text-muted-foreground">{m.notes}</p>
                )}
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}
