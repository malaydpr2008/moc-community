"use client";

import type { ControlBoard, EventChange, Readiness, ReadinessItem } from "@moc-community/api-client";
import { FileUp, Newspaper, Plus, Printer, SlidersHorizontal } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import * as React from "react";

import { Go, Many, Mark, Nothing, OpenRow, PageHead, PART, Rows } from "@/components/domain/event-desk/bits";
import { useEventDesk } from "@/components/domain/event-desk/use-event-desk";
import { orOffline } from "@/lib/connection";
import { dayInWords, deskHref, gameHref, gamesWithoutDraw, gamesWithPlaces } from "@/lib/event-desk";
import { fetchControl } from "@/lib/events/control-api";
import { COMMUNITY_TIME_ZONE, eventState, formatDate, todayIso } from "@/lib/events/dates";
import { timeInWords } from "@/lib/events/event-home";
import { papersHref } from "@/lib/events/papers";
import { fetchReadiness } from "@/lib/events/people-api";
import { sideName } from "@/lib/draw";
import { pickField } from "@/lib/pick";

interface Job {
  key: string;
  href: string;
  title: React.ReactNode;
  sub?: string;
  n?: number;
  hot?: boolean;
}

/** What is missing before the event, each with the page that fixes it (spec 032, FR-028). */
export function useReadiness(slug: string, wanted: boolean, again: unknown): Readiness | null {
  const [data, setData] = React.useState<Readiness | null>(null);
  React.useEffect(() => {
    if (!wanted) return;
    let here = true;
    void orOffline(fetchReadiness(slug)).then((res) => {
      if (here && res.ok && res.data) setData(res.data);
    });
    return () => {
      here = false;
    };
  }, [slug, wanted, again]);
  return data;
}

export function readyHref(slug: string, item: ReadinessItem): string {
  if (item.target === "games") return `/work/events/${slug}/games${item.module_slug ? `#${item.module_slug}` : ""}`;
  if (item.target === "contacts") return `/events/${slug}/info`;
  if (item.target === "people") return deskHref(slug, "entries", { part: "people" });
  const open: Record<string, string> = {
    no_organizer_name: "organizer",
    no_event_date: "name",
    event_date_past: "name",
    no_venue: "place",
    cultural_limit: "limits",
  };
  return deskHref(slug, "settings", { open: open[item.code] });
}

const LIVE_AGAIN_MS = 30_000;

function useLiveBoard(slug: string, wanted: boolean): ControlBoard | null {
  const [board, setBoard] = React.useState<ControlBoard | null>(null);
  React.useEffect(() => {
    if (!wanted) return;
    let here = true;
    const ask = () => {
      if (document.visibilityState !== "visible") return;
      void orOffline(fetchControl(slug)).then((res) => {
        if (here && res.ok && res.data) setBoard(res.data);
      });
    };
    ask();
    const timer = setInterval(ask, LIVE_AGAIN_MS);
    return () => {
      here = false;
      clearInterval(timer);
    };
  }, [slug, wanted]);
  return board;
}

function LiveNow({ board, slug }: { board: ControlBoard; slug: string }) {
  const t = useTranslations("desk.today");
  const locale = useLocale();
  const live = board.places.flatMap((place) => place.items.filter((i) => i.status === "LIVE").map((item) => ({ place, item })));
  return (
    <section className="space-y-1">
      <h2 className={PART}>{t("live")}</h2>
      {live.length === 0 ? (
        <Nothing>{t("nothingLive")}</Nothing>
      ) : (
        <Rows>
          {live.slice(0, 8).map(({ place, item }) => (
            <OpenRow
              key={item.id}
              href={`/work/events/${slug}/control`}
              title={
                item.kind === "MATCH"
                  ? t("versus", { a: sideName(item.side_a, locale), b: sideName(item.side_b, locale) })
                  : [item.side_a, item.side_b].filter(Boolean).join(", ") || pickField(locale, place, "name")
              }
              after={<Mark mood="live">{t("liveMark")}</Mark>}
            >
              {[pickField(locale, place, "module_name"), pickField(locale, place, "name")].filter(Boolean).join(", ")}
            </OpenRow>
          ))}
        </Rows>
      )}
    </section>
  );
}

function LastChanges({ changes }: { changes: readonly EventChange[] }) {
  const t = useTranslations("desk.changes");
  const locale = useLocale();
  if (!changes.length) return null;
  const when = (iso: string) => {
    const day = todayIso(new Date(iso));
    const time = timeInWords(locale, iso);
    return day === todayIso() ? time : `${formatDate(locale, day, false)}, ${time}`;
  };
  const text = (c: EventChange) => {
    const key = c.action.replaceAll(".", "_");
    return t(t.has(key) ? key : "other", { what: c.label });
  };
  return (
    <section>
      <h2 className={PART}>{t("title")}</h2>
      <Rows>
        {changes.map((c) => (
          <li key={c.id} className="py-3">
            <span className="block break-words font-bold leading-6">{text(c)}</span>
            <span className="block break-words text-muted-foreground">{[c.who, when(c.at)].filter(Boolean).join(", ")}</span>
          </li>
        ))}
      </Rows>
    </section>
  );
}

export function TodayPage() {
  const t = useTranslations("desk.today");
  const tReady = useTranslations("ready");
  const locale = useLocale();
  const desk = useEventDesk();
  const { slug, festival, board, may, waiting, groups } = desk;
  const state = eventState(festival?.start_date, festival?.end_date);
  const onNow = state.kind === "live";
  const live = useLiveBoard(slug, onNow && may.control);
  const ready = useReadiness(slug, may.manage && !["LIVE", "COMPLETED", "ARCHIVED"].includes(festival?.status ?? ""), festival);

  if (!festival) return null;

  const names = (list: readonly string[]) => list.slice(0, 5).join(", ") + (list.length > 5 ? " …" : "");
  const undrawn = gamesWithoutDraw(groups);
  // From the first event day on: before it, nobody can have won.
  const unwon = may.results && (onNow || state.kind === "finished") ? gamesWithPlaces(groups).open : [];
  const gameNames = (found: typeof undrawn) => names(found.map((x) => pickField(locale, x.groups[0], "module_name")));
  const gamePage = (found: typeof undrawn) =>
    found.length === 1 ? gameHref(slug, found[0]!.slug, "draw", found[0]!.groups[0]?.id) : deskHref(slug, "games", { show: "noDraw" });

  const readyJob = (item: ReadinessItem, i: number): Job => ({
    key: `${item.code}${item.module_id ?? ""}${i}`,
    href: readyHref(slug, item),
    hot: item.level === "BLOCK",
    title: tReady.has(`code.${item.code}`)
      ? tReady(`code.${item.code}`, {
          game: pickField(locale, item, "module_name"),
          value: /^\d{4}-\d\d-\d\dT/.test(item.value) ? formatDate(locale, todayIso(new Date(item.value))) : item.value,
        })
      : item.code,
    sub: item.level === "BLOCK" ? t("mustFix") : undefined,
  });
  const items = ready?.items ?? [];
  const kinds = (["entries", "edits", "claims", "nominations"] as const).filter((k) => waiting[k] > 0);
  const jobs: Job[] = [
    ...items.filter((i) => i.level === "BLOCK").map(readyJob),
    ...(may.manage && waiting.all > 0
      ? [
          {
            key: "requests",
            href: deskHref(slug, "entries"),
            n: waiting.all,
            hot: true,
            title: t("requests", { count: waiting.all }),
            sub: kinds.map((k) => t(`kind.${k}`, { count: waiting[k] })).join(", "),
          },
        ]
      : []),
    ...(undrawn.length
      ? [{ key: "draws", href: gamePage(undrawn), n: undrawn.length, title: t("noDraw", { count: undrawn.length }), sub: gameNames(undrawn) }]
      : []),
    ...(unwon.length
      ? [
          {
            key: "winners",
            href: deskHref(slug, "winners"),
            n: unwon.length,
            title: t("noWinners", { count: unwon.length }),
            sub: names([...new Set(unwon.map((g) => pickField(locale, g, "module_name")))]),
          },
        ]
      : []),
    ...(board?.no_time
      ? [{ key: "times", href: `/work/events/${slug}/plan`, n: board.no_time, title: t("noTime", { count: board.no_time }), sub: t("noTimeSub") }]
      : []),
    ...(desk.volunteers
      ? [{ key: "volunteers", href: `/work/events/${slug}/roles`, n: desk.volunteers, title: t("volunteers", { count: desk.volunteers }), sub: t("volunteersSub") }]
      : []),
    ...(desk.news
      ? [{ key: "news", href: `/work/events/${slug}/news`, n: desk.news, title: t("news", { count: desk.news }), sub: t("newsSub") }]
      : []),
    ...items.filter((i) => i.level !== "BLOCK").map((item, i) => {
      const job = readyJob(item, i);
      // These two say how many, so they look like the other lines.
      return item.code === "people_same" || item.code === "people_over_limit"
        ? { ...job, n: Number(item.value) || undefined, title: t(item.code, { count: Number(item.value) || 0 }), sub: t(`${item.code}_sub`) }
        : job;
    }),
  ];

  const now = new Intl.DateTimeFormat("en-CA", { timeZone: COMMUNITY_TIME_ZONE }).format(new Date());
  const sub = [
    dayInWords(locale, now),
    state.kind === "startsIn"
      ? t("startsIn", { count: state.days })
      : state.kind === "live"
        ? t("dayOf", { day: state.day, of: state.of })
        : state.kind === "finished"
          ? t("over")
          : t("noDate"),
  ].join(", ");

  const matches = board?.jobs.find((j) => j.key === "results")?.total;
  const numbers: [string, number | undefined][] = [
    ["people", board?.people],
    ["entries", groups.reduce((n, g) => n + g.entries, 0)],
    ["games", festival.modules.length],
    ["matches", matches ?? festival.modules.reduce((n, m) => n + m.categories.reduce((k, c) => k + (c.matches_count ?? 0), 0), 0)],
  ];

  return (
    <div className="space-y-5">
      <PageHead title={t("title")} sub={sub} />
      {onNow && may.control && (
        <Go href={`/work/events/${slug}/control`} look="dark" icon={SlidersHorizontal} className="min-h-14 w-full lg:hidden">
          {live?.needs.length ? t("controlNeeds", { count: live.needs.length }) : t("control")}
        </Go>
      )}
      <div className="grid gap-x-10 gap-y-7 lg:grid-cols-[minmax(0,1.42fr)_minmax(0,1fr)]">
        <div className="min-w-0 space-y-7">
          {live && live.needs.length > 0 && (
            <section>
              <h2 className={PART}>{t("needsYou")}</h2>
              <Rows>
                <OpenRow href={`/work/events/${slug}/control`} title={t("inControl", { count: live.needs.length })} before={<Many n={live.needs.length} hot />}>
                  {t("inControlSub")}
                </OpenRow>
              </Rows>
            </section>
          )}
          {live && <LiveNow board={live} slug={slug} />}
          <section>
            <h2 className={PART}>{t("next")}</h2>
            {jobs.length === 0 ? (
              <div className="pt-2">
                <Nothing>{t("allDone")}</Nothing>
              </div>
            ) : (
              <Rows>
                {jobs.map((job) => (
                  <OpenRow key={job.key} href={job.href} title={job.title} before={<Many n={job.n ?? "!"} hot={job.hot} />}>
                    {job.sub}
                  </OpenRow>
                ))}
              </Rows>
            )}
          </section>
        </div>
        <div className="min-w-0 space-y-7">
          <section className="space-y-2.5">
            <h2 className={PART}>{t("quick")}</h2>
            <div className="grid grid-cols-2 gap-2">
              {may.manage && (
                <>
                  <Go href={deskHref(slug, "games", { show: "add" })} icon={Plus}>
                    {t("addEntry")}
                  </Go>
                  <Go href={deskHref(slug, "files")} icon={FileUp}>
                    {t("import")}
                  </Go>
                </>
              )}
              {may.manage && (
                <Go href={papersHref(slug)} icon={Printer}>
                  {t("print")}
                </Go>
              )}
              {desk.news !== null && (
                <Go href={`/work/events/${slug}/news/new`} icon={Newspaper}>
                  {t("write")}
                </Go>
              )}
            </div>
          </section>
          <section className="space-y-2.5">
            <h2 className={PART}>{t("soFar")}</h2>
            <dl className="grid grid-cols-4 gap-2.5">
              {numbers.map(([key, n]) =>
                n === undefined ? null : (
                  <div key={key} className="flex min-w-0 flex-col-reverse border-t-2 border-foreground pt-1.5">
                    <dt className="break-words text-muted-foreground">{t(`count.${key}`, { count: n })}</dt>
                    <dd className="text-2xl font-bold tabular-nums">{n}</dd>
                  </div>
                ),
              )}
            </dl>
          </section>
          <LastChanges changes={board?.changes ?? []} />
        </div>
      </div>
    </div>
  );
}
