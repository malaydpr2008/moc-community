"use client";

import * as React from "react";
import { Maximize, Megaphone, Settings, X } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import type { CategoryWinners, EventNotice, LiveItem, StandingsRow } from "@moc-community/api-client";

import { useSite } from "@/components/domain/site-provider";
import { fetchCategoryStandings } from "@/lib/events/api";
import { clockTime, itemState } from "@/lib/live";
import { pick, pickField } from "@/lib/pick";
import { mediaPath, siteInitials, siteName } from "@/lib/site/shared";
import { cn } from "@/lib/utils";
import { sideName } from "@/lib/draw";
import { useLiveFeed, useNow } from "./use-live-feed";

export const TV_SCREENS = ["live", "upNext", "finished", "standings", "medals", "notices"] as const;
type Screen = (typeof TV_SCREENS)[number];

interface TvSettings {
  screens: Screen[];
  pinned: Screen | "";
  seconds: number;
}

const DEFAULTS: TvSettings = { screens: [...TV_SCREENS], pinned: "", seconds: 12 };
const INTERRUPT_MS = 30_000;
const PER_SCREEN = 4;

function loadSettings(slug: string): TvSettings {
  try {
    const raw = window.localStorage.getItem(`moc:tv:${slug}`);
    if (!raw) return DEFAULTS;
    const parsed = JSON.parse(raw) as Partial<TvSettings>;
    return {
      screens: (parsed.screens ?? DEFAULTS.screens).filter((s): s is Screen => TV_SCREENS.includes(s as Screen)),
      pinned: TV_SCREENS.includes(parsed.pinned as Screen) ? (parsed.pinned as Screen) : "",
      seconds: Math.min(60, Math.max(5, Number(parsed.seconds) || DEFAULTS.seconds)),
    };
  } catch {
    return DEFAULTS;
  }
}

/** Keeps the screen awake while TV mode is open, where the browser allows it. */
function useWakeLock() {
  React.useEffect(() => {
    type Sentinel = { release: () => Promise<void> };
    let sentinel: Sentinel | null = null;
    const nav = navigator as Navigator & { wakeLock?: { request: (type: "screen") => Promise<Sentinel> } };
    const request = () => {
      if (document.visibilityState !== "visible" || !nav.wakeLock) return;
      nav.wakeLock
        .request("screen")
        .then((s) => {
          sentinel = s;
        })
        .catch(() => {});
    };
    request();
    document.addEventListener("visibilitychange", request);
    return () => {
      document.removeEventListener("visibilitychange", request);
      void sentinel?.release().catch(() => {});
    };
  }, []);
}

function sides(item: LiveItem, tbd: string, locale: string) {
  if (item.kind === "performance") return [item.performer_name];
  return [sideName(item.side_a_name, locale) || tbd, sideName(item.side_b_name, locale) || tbd];
}

function TvItem({ item }: { item: LiveItem }) {
  const t = useTranslations("live");
  const locale = useLocale();
  const state = itemState(item);
  const finished = state === "finished";
  const names = sides(item, t("tbd"), locale);
  return (
    <div
      className={cn(
        "flex min-h-0 flex-col justify-between rounded-3xl border-2 bg-white/5 p-7",
        state === "live" ? "border-red-500" : "border-white/15",
      )}
    >
      <p className="truncate text-[28px] font-semibold text-white/70">
        {pickField(locale, item, "module_name")} · {pickField(locale, item, "category_name")}
        {item.round_label ? ` · ${pickField(locale, item, "round_label")}` : ""}
      </p>
      <div className="mt-4 flex items-center justify-between gap-6">
        <div className="min-w-0 space-y-2">
          {names.map((name, i) => (
            <p
              key={i}
              className={cn(
                "truncate text-[44px] font-extrabold leading-tight",
                finished && item.winner_side && item.winner_side !== (i === 0 ? "A" : "B") && "opacity-50",
              )}
            >
              {name}
            </p>
          ))}
          {item.kind === "performance" && item.title_or_topic && (
            <p className="truncate text-[32px] text-white/70">{item.title_or_topic}</p>
          )}
        </div>
        {item.score_summary && (
          <p
            className={cn(
              "shrink-0 text-[56px] font-black tabular-nums",
              state === "live" ? "text-red-400" : "text-white",
            )}
          >
            {item.score_summary}
          </p>
        )}
      </div>
      <p className="mt-4 text-[28px] font-semibold text-white/70">
        {[item.place, item.scheduled_at && !finished ? clockTime(locale, item.scheduled_at) : "", state === "delayed" ? t("state.delayed") : ""]
          .filter(Boolean)
          .join(" · ")}
      </p>
    </div>
  );
}

function ItemsScreen({ items }: { items: LiveItem[] }) {
  return (
    <div className={cn("grid h-full gap-6", items.length > 1 ? "grid-cols-2" : "grid-cols-1", items.length > 2 && "grid-rows-2")}>
      {items.slice(0, PER_SCREEN).map((item) => (
        <TvItem key={`${item.kind}-${item.id}`} item={item} />
      ))}
    </div>
  );
}

function MedalsScreen({ winners }: { winners: CategoryWinners[] }) {
  const locale = useLocale();
  return (
    <div className="grid h-full grid-cols-2 gap-6">
      {winners.slice(0, PER_SCREEN).map((w) => (
        <div key={w.category_id} className="rounded-3xl border-2 border-amber-400/60 bg-white/5 p-7">
          <p className="text-[28px] font-semibold text-white/70">
            {pickField(locale, w, "module_name")} · {pickField(locale, w, "category_name")}
          </p>
          <ol className="mt-4 space-y-3">
            {w.places.map((p) => (
              <li key={`${p.rank}-${p.registration_id}`} className="flex items-center gap-4 text-[40px] font-extrabold">
                <span className={cn("w-14 text-center", p.rank === 1 ? "text-amber-400" : p.rank === 2 ? "text-stone-300" : "text-orange-400")}>
                  {p.rank}
                </span>
                <span className="truncate">{p.name}</span>
              </li>
            ))}
          </ol>
        </div>
      ))}
    </div>
  );
}

function StandingsScreen({ title, rows }: { title: string; rows: StandingsRow[] }) {
  const t = useTranslations("live.tv");
  return (
    <div className="h-full rounded-3xl border-2 border-white/15 bg-white/5 p-8">
      <p className="mb-4 text-[32px] font-bold text-white/80">{title}</p>
      <table className="w-full text-[36px]">
        <thead className="text-[26px] uppercase tracking-wide text-white/60">
          <tr>
            <th className="w-16 text-left">#</th>
            <th className="text-left">{t("player")}</th>
            <th className="w-32 text-right">{t("played")}</th>
            <th className="w-32 text-right">{t("won")}</th>
            <th className="w-36 text-right">{t("points")}</th>
          </tr>
        </thead>
        <tbody>
          {rows.slice(0, 8).map((r, i) => (
            <tr key={r.registration_id} className="border-t border-white/10">
              <td className="py-2 font-mono">{i + 1}</td>
              <td className="truncate py-2 font-bold">{r.display_name}</td>
              <td className="py-2 text-right tabular-nums">{r.played}</td>
              <td className="py-2 text-right tabular-nums">{r.won}</td>
              <td className="py-2 text-right font-extrabold tabular-nums">{r.points}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function NoticesScreen({ notices, big = false }: { notices: EventNotice[]; big?: boolean }) {
  const locale = useLocale();
  return (
    <div className="flex h-full flex-col gap-6">
      {notices.slice(0, big ? 1 : 3).map((n) => (
        <div
          key={n.id}
          className={cn(
            "flex flex-1 items-center gap-8 rounded-3xl p-10",
            n.important ? "bg-red-600" : "border-2 border-white/15 bg-white/5",
          )}
        >
          <Megaphone className={cn("shrink-0", big ? "h-24 w-24" : "h-14 w-14")} />
          <div className="min-w-0">
            <p className={cn("whitespace-pre-line font-extrabold leading-tight", big ? "text-[72px]" : "text-[48px]")}>
              {pick(locale, n.text, n.text_hi)}
            </p>
            <p className="mt-3 text-[28px] font-semibold opacity-80">{clockTime(locale, n.created_at)}</p>
          </div>
        </div>
      ))}
    </div>
  );
}

/**
 * Spec 019 US6: a full-screen view for a TV or projector at the venue. It cycles by itself through the
 * screens that have something to show; a new Important notice interrupts for 30 seconds. Settings are
 * kept on this computer. One timer, data replaced on each refresh: it can run all day.
 */
export function TvMode({ slug, title }: { slug: string; title: string }) {
  const t = useTranslations("live.tv");
  const locale = useLocale();
  const { site } = useSite();
  const now = useNow(1000);
  const { feed, offline } = useLiveFeed(slug);
  const [settings, setSettings] = React.useState<TvSettings>(DEFAULTS);
  const [showSettings, setShowSettings] = React.useState(false);
  const [index, setIndex] = React.useState(0);
  const [interrupt, setInterrupt] = React.useState<{ notice: EventNotice; until: number } | null>(null);
  const [standings, setStandings] = React.useState<{ title: string; rows: StandingsRow[] } | null>(null);
  const seen = React.useRef<Set<string> | null>(null);
  useWakeLock();

  React.useEffect(() => setSettings(loadSettings(slug)), [slug]);
  const save = (next: TvSettings) => {
    setSettings(next);
    try {
      window.localStorage.setItem(`moc:tv:${slug}`, JSON.stringify(next));
    } catch {
      // private mode: settings last until the page closes
    }
  };

  // A new Important notice interrupts the cycle (the ones already there when TV mode opened do not).
  React.useEffect(() => {
    const notices = feed?.notices ?? [];
    if (!feed) return;
    if (seen.current === null) {
      seen.current = new Set(notices.map((n) => n.id));
      return;
    }
    const fresh = notices.find((n) => n.important && !seen.current?.has(n.id));
    for (const n of notices) seen.current.add(n.id);
    if (fresh) setInterrupt({ notice: fresh, until: Date.now() + INTERRUPT_MS });
  }, [feed]);

  // Standings of a running league group (the first round-robin group with a live or recent match).
  const leagueCategory = React.useMemo(() => {
    const items = [...(feed?.live ?? []), ...(feed?.just_finished ?? []), ...(feed?.up_next ?? [])];
    return items.find((i) => i.category_format === "ROUND_ROBIN") ?? null;
  }, [feed]);
  const leagueId = leagueCategory?.category_id;
  const leagueTitle = leagueCategory
    ? `${pickField(locale, leagueCategory, "module_name")} · ${pickField(locale, leagueCategory, "category_name")}`
    : "";
  const version = feed?.version;
  React.useEffect(() => {
    if (!leagueId) {
      setStandings(null);
      return;
    }
    let active = true;
    void fetchCategoryStandings(leagueId).then((res) => {
      if (active && res.ok && res.data) setStandings({ title: leagueTitle, rows: res.data });
    });
    return () => {
      active = false;
    };
  }, [leagueId, leagueTitle, version]);

  const content: Record<Screen, boolean> = {
    live: Boolean(feed?.live?.length),
    upNext: Boolean(feed?.up_next?.length),
    finished: Boolean(feed?.just_finished?.length),
    standings: Boolean(standings?.rows.length),
    medals: Boolean(feed?.highlights?.length),
    notices: Boolean(feed?.notices?.length),
  };
  const cycle = settings.screens.filter((s) => content[s]);
  const cycleKey = cycle.join(",");

  React.useEffect(() => {
    if (settings.pinned) return;
    const timer = window.setInterval(() => setIndex((i) => i + 1), settings.seconds * 1000);
    return () => window.clearInterval(timer);
  }, [settings.pinned, settings.seconds, cycleKey]);

  const interrupting = interrupt && interrupt.until > now ? interrupt.notice : null;
  const screen: Screen | null = settings.pinned || (cycle.length ? cycle[index % cycle.length] : null) || null;

  const fullscreen = () => {
    if (document.fullscreenElement) void document.exitFullscreen().catch(() => {});
    else void document.documentElement.requestFullscreen().catch(() => {});
  };

  let body: React.ReactNode;
  if (interrupting) body = <NoticesScreen notices={[interrupting]} big />;
  else if (!screen) body = <p className="m-auto text-center text-[48px] font-bold text-white/70">{t("nothing")}</p>;
  else if (screen === "live") body = <ItemsScreen items={feed?.live ?? []} />;
  else if (screen === "upNext") body = <ItemsScreen items={feed?.up_next ?? []} />;
  else if (screen === "finished") body = <ItemsScreen items={feed?.just_finished ?? []} />;
  else if (screen === "medals") body = <MedalsScreen winners={feed?.highlights ?? []} />;
  else if (screen === "standings" && standings) body = <StandingsScreen title={standings.title} rows={standings.rows} />;
  else body = <NoticesScreen notices={feed?.notices ?? []} />;

  const screenTitle = interrupting ? t("important") : screen ? t(`screens.${screen}`) : "";
  const logo = site.logoUrl ? mediaPath(site.logoUrl) : null;
  const latestImportant = (feed?.notices ?? []).find((n) => n.important);

  return (
    <div
      className="fixed inset-0 z-[200] flex flex-col bg-stone-950 p-8 text-white"
      onDoubleClick={fullscreen}
      lang={locale}
    >
      <header className="mb-6 flex items-center gap-6">
        {logo ? (
          // eslint-disable-next-line @next/next/no-img-element
          <img src={logo} alt="" className="h-20 w-20 rounded-2xl object-cover" />
        ) : (
          <span className="flex h-20 w-20 items-center justify-center rounded-2xl bg-orange-600 text-[32px] font-black">
            {siteInitials(site, locale)}
          </span>
        )}
        <div className="min-w-0 flex-1">
          <p className="truncate text-[28px] font-semibold text-white/70">{siteName(site, locale)}</p>
          <p className="truncate text-[44px] font-extrabold leading-tight">{title}</p>
        </div>
        <div className="text-right">
          <p className="text-[56px] font-black tabular-nums">{clockTime(locale, now)}</p>
          {offline && <p className="text-[24px] font-semibold text-amber-400">{t("offline")}</p>}
        </div>
      </header>

      <div className="mb-4 flex items-center gap-4">
        <h1 className={cn("text-[40px] font-extrabold", interrupting ? "text-red-400" : "text-orange-400")}>
          {screenTitle}
        </h1>
        {screen === "live" && !interrupting && (
          <span className="h-5 w-5 animate-pulse rounded-full bg-red-500" aria-hidden="true" />
        )}
      </div>

      <main className="min-h-0 flex-1">{body}</main>

      {latestImportant && !interrupting && screen !== "notices" && (
        <footer className="mt-6 flex items-center gap-4 rounded-2xl bg-red-600 px-6 py-4 text-[32px] font-bold">
          <Megaphone className="h-10 w-10 shrink-0" />
          <p className="truncate">{pick(locale, latestImportant.text, latestImportant.text_hi)}</p>
        </footer>
      )}

      <button
        type="button"
        onClick={() => setShowSettings((v) => !v)}
        aria-label={t("settings")}
        className="absolute bottom-0 right-0 rounded-full p-1.5 text-white/20 hover:bg-white/10 hover:text-white focus:text-white"
      >
        <Settings className="h-5 w-5" />
      </button>

      {showSettings && (
        <div className="absolute bottom-16 right-4 w-[360px] space-y-4 rounded-2xl bg-stone-900 p-5 text-base shadow-2xl ring-1 ring-white/10">
          <div className="flex items-center justify-between">
            <p className="font-bold">{t("settings")}</p>
            <button type="button" onClick={() => setShowSettings(false)} aria-label={t("close")}>
              <X className="h-5 w-5" />
            </button>
          </div>
          <fieldset className="space-y-1">
            <legend className="mb-1 text-sm text-white/60">{t("screensInCycle")}</legend>
            {TV_SCREENS.map((s) => (
              <label key={s} className="flex items-center gap-2">
                <input
                  type="checkbox"
                  checked={settings.screens.includes(s)}
                  onChange={(e) =>
                    save({
                      ...settings,
                      screens: e.target.checked ? [...settings.screens, s] : settings.screens.filter((x) => x !== s),
                    })
                  }
                  className="h-4 w-4 accent-orange-500"
                />
                {t(`screens.${s}`)}
              </label>
            ))}
          </fieldset>
          <label className="block text-sm text-white/60">
            {t("pin")}
            <select
              value={settings.pinned}
              onChange={(e) => save({ ...settings, pinned: e.target.value as Screen | "" })}
              className="mt-1 w-full rounded-lg bg-stone-800 p-2 text-white"
            >
              <option value="">{t("noPin")}</option>
              {TV_SCREENS.map((s) => (
                <option key={s} value={s}>
                  {t(`screens.${s}`)}
                </option>
              ))}
            </select>
          </label>
          <label className="block text-sm text-white/60">
            {t("seconds")}
            <input
              type="number"
              min={5}
              max={60}
              value={settings.seconds}
              onChange={(e) => save({ ...settings, seconds: Math.min(60, Math.max(5, Number(e.target.value) || 12)) })}
              className="mt-1 w-full rounded-lg bg-stone-800 p-2 text-white"
            />
          </label>
          <button
            type="button"
            onClick={fullscreen}
            className="inline-flex w-full items-center justify-center gap-2 rounded-lg bg-orange-600 p-3 font-bold"
          >
            <Maximize className="h-5 w-5" />
            {t("fullscreen")}
          </button>
          <p className="text-xs text-white/50">{t("tip")}</p>
        </div>
      )}
    </div>
  );
}
