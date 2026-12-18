"use client";

import { Plus, Trophy } from "lucide-react";
import { useTranslations } from "next-intl";
import { useEffect, useState } from "react";

import { useAuth } from "@/components/domain/auth-provider";
import { ShareButton } from "@/components/domain/ShareButton";
import { Link } from "@/i18n/routing";
import { fetchCasualMatches } from "@/lib/events/api";
import { LOCAL_GAME_PRESETS } from "@/lib/events/templates";
import { localDb, type LocalMatchRecord } from "@/lib/offline/db";

export function CasualPageClient() {
  const t = useTranslations("casual");
  const { session } = useAuth();
  const [matches, setMatches] = useState<LocalMatchRecord[]>([]);
  const [selectedGame, setSelectedGame] = useState<string>("");
  const [loading, setLoading] = useState(true);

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
        if (list.length) await localDb.matches.bulkPut(list).catch(() => {});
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
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="font-heading text-3xl font-extrabold text-foreground">{t("title")}</h1>
          <p className="mt-1 text-sm text-muted-foreground">{t("subtitle")}</p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <ShareButton title={t("title")} text={t("subtitle")} />
          <Link
            href={session?.authenticated ? "/casual/new" : "/auth/login"}
            className="inline-flex min-h-11 items-center gap-2 rounded-lg bg-primary px-4 py-2 text-sm font-semibold text-primary-foreground shadow-xs hover:opacity-95"
          >
            <Plus className="h-4 w-4" />
            {t("logCasualMatch")}
          </Link>
        </div>
      </div>

      {/* Game filter chips */}
      <div className="flex flex-wrap gap-2">
        <button
          type="button"
          onClick={() => setSelectedGame("")}
          className={`min-h-10 rounded-full px-4 text-xs font-semibold ${
            selectedGame === ""
              ? "bg-primary text-primary-foreground"
              : "border border-border bg-card text-muted-foreground"
          }`}
        >
          {t("allGames")}
        </button>
        {LOCAL_GAME_PRESETS.map((preset) => {
          const slug = preset.key.replace("_", "-");
          return (
            <button
              key={preset.key}
              type="button"
              onClick={() => setSelectedGame(slug)}
              className={`min-h-10 rounded-full px-4 text-xs font-semibold ${
                selectedGame === slug
                  ? "bg-primary text-primary-foreground"
                  : "border border-border bg-card text-muted-foreground"
              }`}
            >
              {preset.name}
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
        <div className="rounded-xl border border-dashed border-border bg-card p-10 text-center">
          <Trophy className="mx-auto h-10 w-10 text-muted-foreground/60" />
          <h2 className="mt-3 font-heading text-lg font-bold">{t("emptyTitle")}</h2>
          <p className="mt-1 text-sm text-muted-foreground">{t("emptySubtitle")}</p>
        </div>
      ) : (
        <div className="grid gap-4 md:grid-cols-2">
          {matches.map((m) => {
            const summary = String(m.score_payload?.summary ?? "");
            return (
              <div key={m.id} className="rounded-xl border border-border bg-card p-5 shadow-xs">
                <div className="mb-2 flex items-center justify-between text-xs">
                  <span className="rounded-full bg-orange-50 px-2.5 py-0.5 font-bold text-orange-700 dark:bg-orange-950/60 dark:text-orange-300">
                    {m.module_name || t("casualBadge")}
                  </span>
                  <span className="text-muted-foreground">{m.status}</span>
                </div>
                <div className="text-base font-bold text-foreground">
                  <span className={m.winner_side === "A" ? "text-emerald-600" : ""}>
                    {m.side_a_name}
                  </span>{" "}
                  <span className="text-muted-foreground">vs</span>{" "}
                  <span className={m.winner_side === "B" ? "text-emerald-600" : ""}>
                    {m.side_b_name}
                  </span>
                </div>
                {summary && (
                  <div className="mt-1.5 text-sm font-semibold text-muted-foreground tabular-nums">
                    {summary}
                  </div>
                )}
                {m.notes && (
                  <p className="mt-2 text-xs text-muted-foreground">{m.notes}</p>
                )}
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}
