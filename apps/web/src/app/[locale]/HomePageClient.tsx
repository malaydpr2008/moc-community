"use client";

import { Calendar, Flame, MapPin, Sparkles, Trophy } from "lucide-react";
import { useTranslations } from "next-intl";
import { useEffect, useState } from "react";

import { InstallPwaBanner } from "@/components/domain/install-pwa-banner";
import { ShareButton } from "@/components/domain/ShareButton";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Link } from "@/i18n/routing";
import { fetchCasualMatches, fetchFestivals } from "@/lib/events/api";
import { LOCAL_CULTURAL_PRESETS, LOCAL_GAME_PRESETS } from "@/lib/events/templates";
import { localDb, type LocalFestivalRecord, type LocalMatchRecord } from "@/lib/offline/db";

export function HomePageClient() {
  const t = useTranslations("home");
  const [festivals, setFestivals] = useState<LocalFestivalRecord[]>([]);
  const [recentMatches, setRecentMatches] = useState<LocalMatchRecord[]>([]);

  useEffect(() => {
    let active = true;
    async function load() {
      const cachedFests = await localDb.festivals
        .filter((f) => !f.is_casual_bucket && f.is_published)
        .toArray();
      const cachedMatches = await localDb.matches
        .filter((m) => !m.score_payload?.bye)
        .toArray();
      if (active) {
        if (cachedFests.length) setFestivals(cachedFests);
        if (cachedMatches.length) setRecentMatches(cachedMatches.slice(0, 6));
      }

      const [fRes, cRes] = await Promise.all([fetchFestivals(false), fetchCasualMatches()]);
      if (active && fRes.ok && fRes.data) {
        const list = fRes.data as unknown as LocalFestivalRecord[];
        setFestivals(list);
        if (list.length) await localDb.festivals.bulkPut(list).catch(() => {});
      }
      if (active && cRes.ok && cRes.data) {
        const list = cRes.data as unknown as LocalMatchRecord[];
        setRecentMatches(list.slice(0, 6));
        if (list.length) await localDb.matches.bulkPut(list).catch(() => {});
      }
    }
    void load();
    return () => {
      active = false;
    };
  }, []);

  const featured = festivals[0] ?? null;

  return (
    <div className="space-y-6">
      {/* Live Featured Festival Hero */}
      <section className="rounded-2xl bg-gradient-to-br from-orange-600 via-orange-600 to-amber-500 p-6 text-white shadow-sm sm:p-8">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <span className="inline-flex items-center gap-1.5 rounded-full bg-white/20 px-3 py-1 text-xs font-bold tracking-wide">
            <Flame className="h-3.5 w-3.5" />
            {t("heroTag")}
          </span>
          {featured && (
            <span className="rounded-full border border-white/30 bg-white/15 px-2.5 py-0.5 text-xs font-semibold">
              {featured.status}
            </span>
          )}
        </div>

        <h1 className="mt-3 text-2xl font-extrabold leading-tight sm:text-3xl">
          {featured ? featured.title : t("heroTitle")}
        </h1>
        <p className="mt-2 max-w-2xl text-sm text-orange-50 sm:text-base">
          {featured?.description || t("heroSubtitle")}
        </p>

        {featured && (featured.start_date || featured.venue) && (
          <div className="mt-3 flex flex-wrap gap-4 text-xs font-medium text-orange-100">
            {featured.start_date && (
              <span className="inline-flex items-center gap-1.5">
                <Calendar className="h-3.5 w-3.5" />
                {featured.start_date}
                {featured.end_date ? ` – ${featured.end_date}` : ""}
              </span>
            )}
            {featured.venue && (
              <span className="inline-flex items-center gap-1.5">
                <MapPin className="h-3.5 w-3.5" />
                {featured.venue}
              </span>
            )}
          </div>
        )}

        <div className="mt-5 flex flex-wrap items-center gap-3">
          <Button
            asChild
            className="bg-white text-orange-700 hover:bg-orange-50 dark:bg-white dark:text-orange-700 dark:hover:bg-orange-100"
          >
            <Link href={featured ? `/events/${featured.slug}` : "/events"}>
              {featured ? t("viewFeaturedFestival") : t("viewEvents")}
            </Link>
          </Button>
          <Button
            asChild
            variant="outline"
            className="border-white/40 bg-orange-800/30 text-white hover:bg-orange-800/50 hover:text-white"
          >
            <Link href="/casual">{t("logCasual")}</Link>
          </Button>
          <ShareButton
            title={featured ? featured.title : t("heroTitle")}
            text={featured?.description || t("heroSubtitle")}
            path={featured ? `/events/${featured.slug}` : undefined}
            showWhatsApp={false}
            className="[&_button]:border-white/40 [&_button]:bg-orange-800/30 [&_button]:text-white [&_button]:hover:bg-orange-800/50"
          />
        </div>
      </section>

      {/* Install PWA Callout */}
      <InstallPwaBanner />

      {/* Unified Sports & Cultural Activities Strip */}
      <section className="space-y-3">
        <h2 className="text-lg font-bold tracking-tight">{t("quickGamesTitle")}</h2>
        <div className="flex flex-wrap gap-2">
          {LOCAL_GAME_PRESETS.filter((p) => p.key !== "generic").map((preset) => (
            <Link
              key={preset.key}
              href="/events"
              className="inline-flex min-h-10 items-center gap-1.5 rounded-full border border-orange-200 bg-card px-4 text-xs font-semibold text-foreground hover:border-orange-400 hover:text-primary dark:border-orange-900/60"
            >
              <Trophy className="h-3.5 w-3.5 text-primary" />
              {preset.name}
            </Link>
          ))}
          {LOCAL_CULTURAL_PRESETS.filter((p) => p.key !== "custom_cultural").map((preset) => (
            <Link
              key={preset.key}
              href="/events"
              className="inline-flex min-h-10 items-center gap-1.5 rounded-full border border-indigo-200 bg-card px-4 text-xs font-semibold text-foreground hover:border-indigo-400 hover:text-indigo-600 dark:border-indigo-900/60 dark:hover:text-indigo-300"
            >
              <Sparkles className="h-3.5 w-3.5 text-indigo-600 dark:text-indigo-400" />
              {preset.name}
            </Link>
          ))}
        </div>
      </section>

      {/* Live Published Festivals & Recent Activity */}
      <section className="space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h2 className="text-lg font-bold tracking-tight">{t("liveActivityTitle")}</h2>
          <Link href="/events" className="text-xs font-semibold text-primary hover:underline">
            {t("viewAllEvents")}
          </Link>
        </div>

        {recentMatches.length === 0 && festivals.length === 0 ? (
          <Card className="border-dashed text-center">
            <CardHeader>
              <CardTitle className="text-base">{t("emptyLiveTitle")}</CardTitle>
              <CardDescription>{t("emptyLiveSubtitle")}</CardDescription>
            </CardHeader>
          </Card>
        ) : (
          <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
            {festivals.slice(0, 3).map((fest) => (
              <Link key={fest.id} href={`/events/${fest.slug}`}>
                <Card className="h-full transition-colors hover:border-orange-300 dark:hover:border-orange-800">
                  <CardHeader>
                    <Badge variant="sports" className="w-fit">
                      <Trophy className="h-3 w-3" />
                      {fest.status}
                    </Badge>
                    <CardTitle className="pt-2">{fest.title}</CardTitle>
                    <CardDescription>{fest.venue || fest.start_date || ""}</CardDescription>
                  </CardHeader>
                </Card>
              </Link>
            ))}

            {recentMatches.slice(0, 3).map((m) => (
              <Card key={m.id} className="transition-colors hover:border-orange-300">
                <CardHeader>
                  <div className="flex items-center justify-between gap-2">
                    <Badge variant="sports">
                      <Trophy className="h-3 w-3" />
                      {m.module_name || t("sportsTag")}
                    </Badge>
                    <span className="text-xs text-muted-foreground">{m.round_label}</span>
                  </div>
                  <CardTitle className="pt-2 text-base">
                    {m.side_a_name} vs {m.side_b_name}
                  </CardTitle>
                </CardHeader>
                <CardContent>
                  <p className="font-mono text-sm font-bold tabular-nums text-foreground">
                    {String(m.score_payload?.summary ?? m.status)}
                  </p>
                </CardContent>
              </Card>
            ))}
          </div>
        )}
      </section>
    </div>
  );
}
