"use client";

import { CalendarDays, Coffee, Maximize2, Minimize2, WifiOff } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import * as React from "react";

import { useAuth } from "@/components/domain/auth-provider";
import { PageDesk } from "@/components/domain/control/page-desk";
import { LiveSpot } from "@/components/domain/event-site/live-spot";
import { Row, type RowJob } from "@/components/domain/event-site/match-row";
import { useEventSchedule } from "@/components/domain/event-site/use-event-schedule";
import { useFestivalBundle } from "@/components/domain/event-site/use-festival-bundle";
import { useMatchRows } from "@/components/domain/event-site/use-match-rows";
import { useScoring } from "@/components/domain/event-site/use-scoring";
import { useLiveFeed, useNow } from "@/components/domain/live/use-live-feed";
import { EventPageShare } from "@/components/domain/site/invite";
import { PAGE_TITLE, SECTION_TITLE } from "@/components/domain/site/plain-list";
import { LoadingBox } from "@/components/ui/loading-box";
import { Link } from "@/i18n/routing";
import { todayIso } from "@/lib/events/dates";
import { manageHref, scorerHref } from "@/lib/events/desk-links";
import { timeInWords } from "@/lib/events/event-home";
import { inSections, type MatchRow } from "@/lib/events/find-match";
import { spotsOf } from "@/lib/events/monitor";
import { askedFor } from "@/lib/events/scoring";
import { pickField } from "@/lib/pick";
import { scoresThis } from "@/lib/roles";
import { cn } from "@/lib/utils";

const NEXT = 8;
const LAST = 5;
const TOOL =
  "inline-flex min-h-12 items-center justify-center gap-2 rounded-[10px] border border-input bg-background px-3 font-bold hover:border-primary focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring";

/**
 * What runs now at every place, what comes next, and the last results (spec 069). Made for a phone; on a
 * screen in the hall it fills the whole screen in dark. Admins run the matches from here too.
 */
export function MonitorPage({ slug }: { slug: string }) {
  const t = useTranslations("monitor");
  const tFind = useTranslations("findMatch");
  const tSchedule = useTranslations("schedule");
  const locale = useLocale();
  const { data, loading, notFound, reload } = useEventSchedule(slug);
  const { bundle, loading: opening, reload: reloadBundle } = useFestivalBundle(slug);
  const { feed, offline, checkedAt, refresh } = useLiveFeed(slug);
  const festivalId = bundle?.festival.id;
  const { news, admin, reload: reloadScoring } = useScoring(slug, festivalId, false);
  const { session } = useAuth();
  const now = useNow(10_000);
  const box = React.useRef<HTMLDivElement>(null);
  const [hall, setHall] = React.useState(false);
  const [game, setGame] = React.useState("");
  const today = todayIso();

  React.useEffect(() => {
    const changed = () => setHall(Boolean(document.fullscreenElement));
    document.addEventListener("fullscreenchange", changed);
    return () => document.removeEventListener("fullscreenchange", changed);
  }, []);

  const rows = useMatchRows(bundle, data);
  const { now: running, next: waiting } = React.useMemo(() => spotsOf(rows, game), [rows, game]);
  const games = React.useMemo(
    () =>
      [...new Map(rows.filter((r) => r.gameSlug && r.state !== "finished").map((r) => [r.gameSlug, r.game]))].sort((a, b) =>
        a[1].localeCompare(b[1], locale),
      ),
    [rows, locale],
  );
  const finished = React.useMemo(
    () => (inSections(rows).find((s) => s.state === "finished")?.rows ?? []).filter((r) => (!game || r.gameSlug === game) && (r.winner || r.score)),
    [rows, game],
  );
  const count = (state: MatchRow["state"]) => rows.filter((r) => r.state === state && (!game || r.gameSlug === game)).length;

  if (((loading && !data) || (opening && !bundle)) && !notFound) {
    return (
      <div className="space-y-4">
        <h1 className={PAGE_TITLE}>{t("title")}</h1>
        <LoadingBox className="h-80 rounded-xl bg-secondary" />
      </div>
    );
  }
  if (notFound || (!data && !bundle)) {
    return (
      <div className="space-y-4">
        <h1 className={PAGE_TITLE}>{t("title")}</h1>
        <p className="rounded-xl bg-secondary p-5">{notFound ? tSchedule("notFound") : tFind("loadError")}</p>
      </div>
    );
  }

  // Nobody can tap on the screen of a hall, and it shows nothing that is only for staff.
  const runs = admin && !hall;
  const manageOf = (r: MatchRow) => (runs && r.itemId ? manageHref(r.itemId) : undefined);
  const jobOf = (r: MatchRow): RowJob | null => {
    if (!hall && r.state === "live" && r.kind === "match" && scoresThis(session.profile?.roles, r.itemId)) {
      return { href: `/work/score/${r.itemId}`, text: tFind("enterPoints"), strong: true };
    }
    const about = runs ? news?.items.get(r.itemId) : undefined;
    if (!about || about.scorer || (!about.asked && r.state !== "live")) return null;
    return {
      href: scorerHref(r.itemId),
      text: about.asked ? tFind("wantToScore", { count: about.asked }) : tFind("chooseScorer"),
      strong: about.asked > 0,
    };
  };
  const toAnswer = runs ? askedFor(news) : 0;
  const reloadAll = () => {
    void reload();
    reloadBundle();
    reloadScoring();
    void refresh();
  };
  const fullScreen = () => {
    if (document.fullscreenElement) void document.exitFullscreen?.().catch(() => {});
    else void box.current?.requestFullscreen?.().catch(() => {});
  };
  const noNet = offline || Boolean(data?.offline);

  return (
    <div
      ref={box}
      className={cn("space-y-5 bg-background text-foreground", hall && "dark overflow-y-auto p-8")}
      style={hall ? { zoom: 1.35 } : undefined}
    >
      <header className="space-y-2">
        <div className="flex items-center justify-between gap-3">
          <h1 className={cn(PAGE_TITLE, "min-w-0 break-words")}>{hall ? pickField(locale, bundle?.festival, "title") || t("title") : t("title")}</h1>
          {hall && <strong className="ml-auto text-4xl tabular-nums">{timeInWords(locale, new Date(now).toISOString())}</strong>}
          <div className="flex shrink-0 gap-2">
            {!hall && (
              <Link href={`/events/${slug}/schedule`} className={TOOL}>
                <CalendarDays className="h-5 w-5 shrink-0 text-primary" aria-hidden="true" />
                {tFind("title")}
              </Link>
            )}
            <button type="button" onClick={fullScreen} aria-label={t(hall ? "leave" : "hall")} className={cn(TOOL, "hidden md:inline-flex")}>
              {hall ? <Minimize2 className="h-5 w-5" aria-hidden="true" /> : <Maximize2 className="h-5 w-5" aria-hidden="true" />}
              {!hall && t("hall")}
            </button>
          </div>
        </div>
        <p className="text-muted-foreground">
          {t("counts", { live: count("live"), next: count("upcoming"), over: count("finished") })}
          {!hall && !noNet && checkedAt && <span className="block">{t("updated", { time: timeInWords(locale, new Date(checkedAt).toISOString()) })}</span>}
        </p>
      </header>
      <PageDesk slug={slug} festivalId={festivalId} onChanged={reloadAll} />

      {noNet && (
        <p role="status" className="flex items-start gap-3 rounded-xl bg-secondary px-4 py-3 font-medium">
          <WifiOff className="mt-0.5 h-5 w-5 shrink-0" aria-hidden="true" />
          {t("offline", { time: checkedAt ? timeInWords(locale, new Date(checkedAt).toISOString()) : "–" })}
        </p>
      )}
      {(feed?.notices ?? []).filter((n) => n.important).map((n) => (
        <p key={n.id} className="break-words rounded-xl bg-accent px-4 py-3 font-bold text-accent-foreground">
          {pickField(locale, n, "text")}
        </p>
      ))}
      {data?.activeBreak && (
        <p role="status" className="flex items-center gap-3 rounded-xl bg-accent px-4 py-3 font-semibold text-accent-foreground">
          <Coffee className="h-5 w-5 shrink-0" aria-hidden="true" />
          {tFind("breakNow", {
            title: pickField(locale, data.activeBreak, "title") || tSchedule("breakTitleDefault"),
            minutes: data.activeBreak.planned_duration_minutes,
          })}
        </p>
      )}
      {toAnswer > 0 && (
        <Link
          href={`/events/${slug}/schedule?scorer=asked`}
          className="flex min-h-13 items-center justify-center rounded-xl bg-stone-900 px-4 text-center font-bold text-white focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring dark:bg-stone-800"
        >
          {tFind("wantToScore", { count: toAnswer })}
        </Link>
      )}

      {!hall && games.length > 1 && (
        <select
          aria-label={tFind("game")}
          value={game}
          onChange={(e) => setGame(e.target.value)}
          className={cn(
            "h-12 w-full rounded-[10px] border border-input bg-background px-2 text-base font-semibold focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring sm:max-w-xs",
            game && "border-primary text-primary",
          )}
        >
          <option value="">{tFind("allGames")}</option>
          {games.map(([value, name]) => (
            <option key={value} value={value}>
              {name}
            </option>
          ))}
        </select>
      )}

      <section aria-label={tFind("section.live")} className="space-y-3">
        {running.length === 0 ? (
          <p className="rounded-xl bg-secondary p-5">{t("nothing")}</p>
        ) : (
          <ul className={cn("grid gap-4 md:grid-cols-2", running.length > 4 && "xl:grid-cols-3")}>
            {running.map((spot) => (
              <LiveSpot key={spot.key} spot={spot} feed={feed?.live} slug={slug} today={today} manageOf={manageOf} jobOf={jobOf} />
            ))}
          </ul>
        )}
      </section>

      <div className="grid gap-6 lg:grid-cols-2 lg:gap-10">
        {waiting.length > 0 && (
          <section>
            <h2 className={cn(SECTION_TITLE, "pb-2")}>{t("waiting")}</h2>
            <ol>
              {waiting.slice(0, NEXT).map((spot) => (
                <Row key={spot.key} row={spot.next!} slug={slug} today={today} manage={manageOf(spot.next!)} {...jobOf(spot.next!)} />
              ))}
            </ol>
          </section>
        )}
        {finished.length > 0 && (
          <section>
            <h2 className={cn(SECTION_TITLE, "pb-2")}>{t("results")}</h2>
            <ol>
              {finished.slice(0, LAST).map((row) => (
                <Row key={row.id} row={row} slug={slug} today={today} manage={manageOf(row)} />
              ))}
            </ol>
          </section>
        )}
      </div>

      {!hall && <EventPageShare page="monitor" title={t("title")} />}
    </div>
  );
}
