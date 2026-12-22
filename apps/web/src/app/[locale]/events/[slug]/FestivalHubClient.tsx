"use client";

import { ArrowLeft, Award, Calendar, CalendarClock, ClipboardList, MapPin, PartyPopper, Radio, Sparkles, Trophy } from "lucide-react";
import { useParams } from "next/navigation";
import { useLocale, useTranslations } from "next-intl";
import { useEffect, useState } from "react";

import { ModuleCard } from "@/components/domain/ModuleCard";
import { OfflineFestivalButton } from "@/components/domain/OfflineFestivalButton";
import { ShareButton } from "@/components/domain/ShareButton";
import { Link } from "@/i18n/routing";
import { fetchFestivalDetail } from "@/lib/events/api";
import { closingTime, hasPassed } from "@/lib/events/intake";
import { localDb, type LocalFestivalRecord, type LocalModuleRecord } from "@/lib/offline/db";
import { pickField } from "@/lib/pick";
import { usesRally } from "@/lib/rally";
import { LiveCricketBanner } from "@/components/domain/event-site/live-cricket-banner";

/** The event's activities; its own header only when the event mini-site's header is not shown (drafts). */
export function FestivalHubClient({ withHeader = true }: { withHeader?: boolean }) {
  const params = useParams<{ slug: string }>();
  const slug = String(params?.slug ?? "");
  const t = useTranslations("events");
  const tLive = useTranslations("live");
  const tNominate = useTranslations("talentNominations");
  const locale = useLocale();

  const [festival, setFestival] = useState<LocalFestivalRecord | null>(null);
  const [modules, setModules] = useState<LocalModuleRecord[]>([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let active = true;
    let fromServer = false;
    // The device copy and the server are asked at the same time: a device store that never answers
    // (some private modes) must not keep the page waiting (spec 019).
    async function fromDevice() {
      const cachedFest = await localDb.festivals.where("slug").equals(slug).first();
      if (!active || fromServer || !cachedFest) return;
      const cachedMods = await localDb.modules.where("festival_id").equals(cachedFest.id).toArray();
      if (!active || fromServer) return;
      setFestival(cachedFest);
      setModules(cachedMods.sort((a, b) => (a.display_order ?? 0) - (b.display_order ?? 0)));
      setLoading(false);
    }
    async function load() {
      void fromDevice().catch(() => {});
      const res = await fetchFestivalDetail(slug).catch(() => null);
      if (active && res && res.ok && res.data) {
        fromServer = true;
        const festRec = res.data as unknown as LocalFestivalRecord;
        const modRecs = (res.data.modules ?? []) as unknown as LocalModuleRecord[];
        setFestival(festRec);
        setModules(modRecs);
        void localDb.festivals.put(festRec).catch(() => {});
        if (modRecs.length) void localDb.modules.bulkPut(modRecs).catch(() => {});
      }
      if (active) setLoading(false);
    }
    if (slug) void load();
    return () => {
      active = false;
    };
  }, [slug]);

  if (loading && !festival) {
    return <div className="h-56 animate-pulse rounded-xl border border-border bg-card" />;
  }

  if (!festival) {
    return (
      <div className="rounded-xl border border-border bg-card p-8 text-center">
        <p className="text-base text-muted-foreground">{t("festivalNotFound")}</p>
        <Link href="/events" className="mt-4 inline-flex min-h-12 items-center text-base font-semibold text-primary">
          {t("backToEvents")}
        </Link>
      </div>
    );
  }

  // After closing, the form still takes late requests (spec 032, FR-029).
  const lateOnly = !festival.public_intake_open && festival.status === "REGISTRATION_CLOSED";
  const formOpen = festival.public_intake_open || lateOnly;
  const funModules = modules.filter((m) => m.kind === "FUN");
  const sportsModules = modules.filter(
    (m) =>
      m.kind !== "FUN" &&
      m.kind !== "CULTURAL" &&
      m.kind !== "OTHER" &&
      m.template_type !== "JUDGE_RUBRIC" &&
      m.template_type !== "PARTICIPATION",
  );
  const culturalModules = modules.filter(
    (m) =>
      m.kind !== "FUN" &&
      (m.kind === "CULTURAL" ||
        m.kind === "OTHER" ||
        m.template_type === "JUDGE_RUBRIC" ||
        m.template_type === "PARTICIPATION"),
  );

  const hasInnings = modules.some(
    (m) =>
      m.template_type === "CRICKET_INNINGS" ||
      usesRally({ module_template_type: m.template_type, module_template_config: m.template_config }),
  );
  const liveModules = modules.filter((m) => m.live_status === "LIVE");
  const nominateLink =
    festival.nominations_open && !hasPassed(festival.nominations_close_at) ? (
      <Link
        href={`/events/${festival.slug}/nominations`}
        className="inline-flex min-h-12 items-center gap-2 rounded-lg border border-border bg-card px-4 text-base font-semibold text-foreground hover:border-primary"
      >
        <Award className="h-4 w-4 shrink-0" aria-hidden="true" />
        {tNominate("openLink")}
      </Link>
    ) : null;

  return (
    <div className="space-y-6">
      {withHeader && (
        <>
      <Link
        href="/events"
        className="inline-flex min-h-12 items-center gap-1.5 text-base font-semibold text-muted-foreground hover:text-foreground"
      >
        <ArrowLeft className="h-4 w-4" />
        {t("backToEvents")}
      </Link>

      <div className="rounded-xl border border-border bg-card p-6 shadow-xs">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div>
            <span className="inline-flex rounded-full bg-orange-50 px-3 py-0.5 text-sm font-bold text-orange-700 dark:bg-orange-950/60 dark:text-orange-300">
              {t(`festivalStatus.${festival.status}`, { defaultValue: festival.status })}
            </span>
            <h1 className="mt-2 font-heading text-3xl font-extrabold text-foreground">
              {pickField(locale, festival, "title")}
            </h1>
            {pickField(locale, festival, "description") && (
              <p className="mt-2 max-w-2xl text-base text-muted-foreground">
                {pickField(locale, festival, "description")}
              </p>
            )}
            <div className="mt-4 flex flex-wrap gap-4 text-base text-muted-foreground">
              {festival.start_date && (
                <span className="inline-flex items-center gap-1.5">
                  <Calendar className="h-4 w-4" />
                  {festival.start_date}
                  {festival.end_date ? ` – ${festival.end_date}` : ""}
                </span>
              )}
              {pickField(locale, festival, "venue") && (
                <span className="inline-flex items-center gap-1.5">
                  <MapPin className="h-4 w-4" />
                  {pickField(locale, festival, "venue")}
                </span>
              )}
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <ShareButton
              title={pickField(locale, festival, "title")}
              text={
                pickField(locale, festival, "description") ||
                pickField(locale, festival, "venue") ||
                undefined
              }
            />
            <OfflineFestivalButton slug={festival.slug} />
            <Link
              href={`/events/${festival.slug}/schedule`}
              className="inline-flex min-h-12 items-center gap-2 rounded-lg border border-border bg-background px-4 text-base font-semibold text-foreground hover:border-primary"
            >
              <CalendarClock className="h-4 w-4" />
              {tLive("openSchedule")}
            </Link>
            {nominateLink}
            {formOpen && (
              <Link
                href={`/events/${festival.slug}/register`}
                className="inline-flex min-h-12 items-center gap-2 rounded-lg bg-primary px-4 text-base font-semibold text-primary-foreground hover:opacity-95"
              >
                {t(lateOnly ? "lateOrFix" : "registerOrFix")}
              </Link>
            )}
          </div>
        </div>
      </div>

        </>
      )}

      {withHeader && <LiveCricketBanner slug={festival.slug} hasInnings={hasInnings} />}

      {!withHeader && (
        <div className="flex flex-wrap justify-end gap-2">
          <Link
            href={`/events/${festival.slug}/schedule`}
            className="inline-flex min-h-12 items-center gap-2 rounded-lg border border-border bg-card px-4 text-base font-semibold text-foreground hover:border-primary"
          >
            <CalendarClock className="h-4 w-4" />
            {tLive("openSchedule")}
          </Link>
          {nominateLink}
          {formOpen && (
            <Link
              href={`/events/${festival.slug}/register`}
              className="inline-flex min-h-12 items-center gap-2 rounded-lg bg-primary px-4 text-base font-semibold text-primary-foreground hover:opacity-95"
            >
              {t(lateOnly ? "lateOrFix" : "registerOrFix")}
            </Link>
          )}
        </div>
      )}

      <section
        aria-label={t("masterSheetBanner.title")}
        className="flex flex-wrap items-center justify-between gap-4 rounded-2xl border border-primary/30 bg-primary/5 p-4 sm:p-5"
      >
        <div className="flex min-w-0 items-start gap-3">
          <div className="flex h-11 w-11 shrink-0 items-center justify-center rounded-xl bg-primary/15 text-primary">
            <ClipboardList className="h-5 w-5" aria-hidden="true" />
          </div>
          <div className="min-w-0 space-y-1">
            <h2 className="font-heading text-lg font-extrabold text-foreground">
              {t("masterSheetBanner.title")}
            </h2>
            <p className="text-base text-muted-foreground">
              {t("masterSheetBanner.subtitle")}
            </p>
          </div>
        </div>
        <Link
          href={`/events/${festival.slug}/participants`}
          className="inline-flex min-h-12 shrink-0 items-center justify-center gap-2 rounded-xl bg-primary px-5 text-base font-bold text-primary-foreground hover:opacity-95"
        >
          {t("masterSheetBanner.cta")}
        </Link>
      </section>

      {liveModules.length > 0 && (
        <section
          aria-label={tLive("liveActivitiesTitle")}
          className="rounded-2xl border-2 border-red-500/70 bg-red-50/70 p-4 dark:bg-red-950/30"
        >
          <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
            <h2 className="flex items-center gap-2 font-heading text-lg font-extrabold text-red-900 dark:text-red-200">
              <Radio className="h-5 w-5 animate-pulse text-red-600 dark:text-red-400" />
              {tLive("liveActivitiesTitle")}
            </h2>
            <Link
              href={`/events/${festival.slug}/schedule`}
              className="inline-flex min-h-12 items-center gap-1.5 rounded-lg border border-red-400/70 bg-background px-3 text-base font-semibold text-red-800 hover:bg-red-100 dark:text-red-200 dark:hover:bg-red-950/60"
            >
              <CalendarClock className="h-4 w-4" />
              {tLive("openSchedule")}
            </Link>
          </div>
          <div className="flex flex-wrap gap-2">
            {liveModules.map((mod) => (
              <Link
                key={mod.id}
                href={`/events/${festival.slug}/activities/${mod.slug}`}
                className="inline-flex min-h-12 items-center gap-2 rounded-full bg-red-600 px-4 text-base font-bold text-white shadow-xs hover:bg-red-700"
              >
                <span className="h-2.5 w-2.5 animate-pulse rounded-full bg-white" />
                {pickField(locale, mod, "name")}
              </Link>
            ))}
          </div>
        </section>
      )}

      {modules.length === 0 ? (
        <div className="rounded-xl border border-dashed border-border bg-card p-8 text-center text-base text-muted-foreground">
          {t("noModulesYet")}
        </div>
      ) : (
        <div className="space-y-6">
          {sportsModules.length > 0 && (
            <section>
              <h2 className="mb-4 flex items-center gap-2 font-heading text-xl font-bold text-foreground">
                <Trophy className="h-5 w-5 text-primary" />
                {t("sportsAndGames")}
                <span className="text-base font-semibold text-muted-foreground tabular-nums">
                  ({sportsModules.length})
                </span>
              </h2>
              <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
                {sportsModules.map((mod) =>
                  mod.live_status === "LIVE" ? (
                    <div
                      key={mod.id}
                      className="flex flex-col overflow-hidden rounded-xl ring-2 ring-red-500/80"
                    >
                      <div className="flex items-center gap-1.5 bg-red-600 px-3 py-1.5 text-sm font-bold text-white">
                        <Radio className="h-3.5 w-3.5 animate-pulse" />
                        {tLive("liveNowBadge")}
                      </div>
                      <ModuleCard festivalSlug={festival.slug} module={mod} closesAt={closingTime(mod, festival)} />
                    </div>
                  ) : (
                    <ModuleCard key={mod.id} festivalSlug={festival.slug} module={mod} closesAt={closingTime(mod, festival)} />
                  ),
                )}
              </div>
            </section>
          )}

          {funModules.length > 0 && (
            <section>
              <h2 className="mb-4 flex items-center gap-2 font-heading text-xl font-bold text-foreground">
                <PartyPopper className="h-5 w-5 text-primary" />
                {t("funGames")}
                <span className="text-base font-semibold text-muted-foreground tabular-nums">
                  ({funModules.length})
                </span>
              </h2>
              <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
                {funModules.map((mod) =>
                  mod.live_status === "LIVE" ? (
                    <div
                      key={mod.id}
                      className="flex flex-col overflow-hidden rounded-xl ring-2 ring-red-500/80"
                    >
                      <div className="flex items-center gap-1.5 bg-red-600 px-3 py-1.5 text-sm font-bold text-white">
                        <Radio className="h-3.5 w-3.5 animate-pulse" />
                        {tLive("liveNowBadge")}
                      </div>
                      <ModuleCard festivalSlug={festival.slug} module={mod} closesAt={closingTime(mod, festival)} />
                    </div>
                  ) : (
                    <ModuleCard key={mod.id} festivalSlug={festival.slug} module={mod} closesAt={closingTime(mod, festival)} />
                  ),
                )}
              </div>
            </section>
          )}

          {culturalModules.length > 0 && (
            <section>
              <h2 className="mb-4 flex items-center gap-2 font-heading text-xl font-bold text-foreground">
                <Sparkles className="h-5 w-5 text-indigo-600 dark:text-indigo-400" />
                {t("culturalAndStage")}
                <span className="text-base font-semibold text-muted-foreground tabular-nums">
                  ({culturalModules.length})
                </span>
              </h2>
              <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
                {culturalModules.map((mod) =>
                  mod.live_status === "LIVE" ? (
                    <div
                      key={mod.id}
                      className="flex flex-col overflow-hidden rounded-xl ring-2 ring-red-500/80"
                    >
                      <div className="flex items-center gap-1.5 bg-red-600 px-3 py-1.5 text-sm font-bold text-white">
                        <Radio className="h-3.5 w-3.5 animate-pulse" />
                        {tLive("liveNowBadge")}
                      </div>
                      <ModuleCard festivalSlug={festival.slug} module={mod} closesAt={closingTime(mod, festival)} />
                    </div>
                  ) : (
                    <ModuleCard key={mod.id} festivalSlug={festival.slug} module={mod} closesAt={closingTime(mod, festival)} />
                  ),
                )}
              </div>
            </section>
          )}
        </div>
      )}
    </div>
  );
}
