"use client";

import * as React from "react";
import { CalendarClock, CheckCircle2, Info, ListOrdered, Medal, Radio, Trophy, Tv, WifiOff } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import type { CategoryWinners, FestivalSections, LiveItem } from "@moc-community/api-client";

import { useAuth } from "@/components/domain/auth-provider";
import { WinnersGrid } from "@/components/domain/site/event-bits";
import { Link } from "@/i18n/routing";
import { fetchFestivalSections, fetchFestivalWinners } from "@/lib/events/api";
import { agoParts, clockTime } from "@/lib/live";
import type { LocalModuleRecord } from "@/lib/offline/db";
import { sideName } from "@/lib/draw";
import { LiveItemCard } from "./live-item-card";
import { AlertsCard, MyEvent } from "./my-event";
import { NoticeBand, NoticesPanel } from "./notices";
import { useFollows, type Follows } from "./use-follows";
import { useLiveFeed, useNow } from "./use-live-feed";

function Block({
  id,
  icon,
  title,
  children,
}: {
  id: string;
  icon: React.ReactNode;
  title: string;
  children: React.ReactNode;
}) {
  return (
    <section aria-labelledby={id} className="space-y-3">
      <h2 id={id} className="flex items-center gap-2 font-heading text-lg font-bold">
        {icon}
        {title}
      </h2>
      {children}
    </section>
  );
}

function Grid({ items, slug, follows }: { items: LiveItem[]; slug: string; follows: Follows }) {
  return (
    <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
      {items.map((item) => (
        <LiveItemCard key={`${item.kind}-${item.id}`} item={item} slug={slug} follows={follows} />
      ))}
    </div>
  );
}

/** "Updated 10 s ago", or the offline mark with the last time. */
function Freshness({ checkedAt, offline }: { checkedAt: number | null; offline: boolean }) {
  const t = useTranslations("live");
  const locale = useLocale();
  const now = useNow();
  if (!checkedAt) return null;
  if (offline) {
    return (
      <p className="inline-flex items-center gap-1.5 text-xs font-semibold text-amber-700 dark:text-amber-300">
        <WifiOff className="h-3.5 w-3.5" />
        {t("offlineSince", { time: clockTime(locale, checkedAt) })}
      </p>
    );
  }
  const ago = agoParts(checkedAt, now);
  return (
    <p className="text-xs text-muted-foreground" aria-live="off">
      {t("updated", { ago: t(`ago.${ago.unit}`, { n: ago.n }) })}
    </p>
  );
}

/**
 * Spec 019 US1: the event Overview as the live hub. Before the event: what comes next and the notices;
 * during: notice band, live now, up next, just finished, today's medals; after: winners first.
 */
export function LiveHub({ slug, modules }: { slug: string; modules: LocalModuleRecord[] }) {
  const t = useTranslations("live");
  const locale = useLocale();
  const { feed, checkedAt, offline, refresh } = useLiveFeed(slug);
  const { session } = useAuth();
  const follows = useFollows(slug);
  const reloadFollows = follows.reload;
  const [winners, setWinners] = React.useState<CategoryWinners[]>([]);
  const [sections, setSections] = React.useState<FestivalSections | null>(null);
  const phase = feed?.phase ?? "undated";
  const version = feed?.version;

  React.useEffect(() => {
    let active = true;
    void fetchFestivalSections(slug).then((res) => active && res.ok && res.data && setSections(res.data));
    return () => {
      active = false;
    };
  }, [slug, version]);

  React.useEffect(() => {
    if (version) reloadFollows();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [version]);

  React.useEffect(() => {
    if (phase !== "after") return;
    let active = true;
    void fetchFestivalWinners(slug).then((res) => active && res.ok && res.data && setWinners(res.data));
    return () => {
      active = false;
    };
  }, [slug, phase]);

  if (!feed) return null;

  const live = feed.live ?? [];
  const upNext = feed.up_next ?? [];
  const finished = feed.just_finished ?? [];
  const highlights = feed.highlights ?? [];
  const notices = feed.notices ?? [];
  const nothing = !live.length && !upNext.length && !finished.length && !notices.length;
  const next = upNext[0];

  const links = (["schedule", "draws", "results", "winners", "info"] as const).filter((s) => sections?.[s]);

  const upNextBlock = upNext.length > 0 && (
    <Block id="hub-up-next" icon={<CalendarClock className="h-5 w-5 text-primary" />} title={t("upNext")}>
      <Grid items={upNext} slug={slug} follows={follows} />
    </Block>
  );
  const finishedBlock = finished.length > 0 && (
    <Block
      id="hub-finished"
      icon={<CheckCircle2 className="h-5 w-5 text-emerald-600" />}
      title={t("justFinished")}
    >
      <Grid items={finished} slug={slug} follows={follows} />
    </Block>
  );

  return (
    <div className="space-y-6">
      <NoticeBand notices={notices} />

      <MyEvent slug={slug} follows={follows} />

      {phase === "after" && winners.length > 0 && (
        <Block id="hub-winners" icon={<Trophy className="h-5 w-5 text-amber-500" />} title={t("winners")}>
          <WinnersGrid winners={winners} />
        </Block>
      )}

      {phase === "during" && (
        <Block id="hub-live" icon={<Radio className="h-5 w-5 text-red-600" />} title={t("liveNow")}>
          {live.length > 0 ? (
            <Grid items={live} slug={slug} follows={follows} />
          ) : (
            <p className="rounded-xl border border-dashed border-border bg-card p-4 text-sm text-muted-foreground">
              {next
                ? next.scheduled_at
                  ? t("nextAt", {
                      time: clockTime(locale, next.scheduled_at),
                      what: sideName(next.side_b_name, locale) ? `${sideName(next.side_a_name, locale)} vs ${sideName(next.side_b_name, locale)}` : sideName(next.side_a_name, locale),
                    })
                  : t("nextUp", {
                      what: sideName(next.side_b_name, locale) ? `${sideName(next.side_a_name, locale)} vs ${sideName(next.side_b_name, locale)}` : sideName(next.side_a_name, locale),
                    })
                : t("nothingLive")}
            </p>
          )}
        </Block>
      )}

      {upNextBlock}
      {finishedBlock}

      {highlights.length > 0 && (
        <Block id="hub-highlights" icon={<Medal className="h-5 w-5 text-amber-500" />} title={t("todaysMedals")}>
          <WinnersGrid winners={highlights} />
        </Block>
      )}

      {phase !== "after" && <AlertsCard slug={slug} follows={follows} />}

      {links.length > 0 && (
        <nav aria-label={t("quickLinks")} className="flex flex-wrap gap-2">
          {links.map((s) => (
            <Link
              key={s}
              href={`/events/${slug}/${s}`}
              className="inline-flex min-h-11 items-center gap-1.5 rounded-full border border-border bg-card px-4 text-sm font-semibold hover:border-orange-300"
            >
              <ListOrdered className="h-4 w-4 text-primary" />
              {t(`links.${s}`)}
            </Link>
          ))}
        </nav>
      )}

      {session.has_workspace_access && (
        <div className="flex flex-wrap gap-2 rounded-xl border border-dashed border-border p-3">
          <span className="w-full text-xs font-semibold uppercase tracking-wide text-muted-foreground">
            {t("staffTools")}
          </span>
          <Link
            href={`/events/${slug}/tv`}
            className="inline-flex min-h-11 items-center gap-1.5 rounded-lg border border-border bg-card px-4 text-sm font-semibold hover:border-primary"
          >
            <Tv className="h-4 w-4" />
            {t("openTv")}
          </Link>
          <Link
            href={`/events/${slug}/info`}
            className="inline-flex min-h-11 items-center gap-1.5 rounded-lg border border-border bg-card px-4 text-sm font-semibold hover:border-primary"
          >
            <Info className="h-4 w-4" />
            {t("editInfo")}
          </Link>
        </div>
      )}

      <NoticesPanel slug={slug} notices={notices} modules={modules} onChanged={() => void refresh()} />

      {!nothing && <Freshness checkedAt={checkedAt} offline={offline} />}
    </div>
  );
}
