"use client";

import * as React from "react";
import { Clock, MapPin, MoveRight } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import type { MatchPublic } from "@moc-community/api-client";

import { useAuth } from "@/components/domain/auth-provider";
import { isBye, scoreSummary, useFestivalBundle } from "@/components/domain/event-site/use-festival-bundle";
import { Link } from "@/i18n/routing";
import { fetchFestivalInfo, moveMatch } from "@/lib/events/api";
import { clockTime, dayLabel, dayOf, fromLocalInput, itemState, toLocalInput } from "@/lib/live";
import { pickField } from "@/lib/pick";
import { cn } from "@/lib/utils";
import { sideName } from "@/lib/draw";
import { StateBadge } from "./live-item-card";

const NO_TIME = "none";
const DELAY_MS = 10 * 60 * 1000;

function stateOf(match: MatchPublic, now: number) {
  const delayed =
    match.status === "SCHEDULED" && !!match.scheduled_at && now - Date.parse(match.scheduled_at) >= DELAY_MS;
  return itemState({ status: match.status, delayed });
}

function MoveForm({
  match,
  places,
  onDone,
}: {
  match: MatchPublic;
  places: string[];
  onDone: (changed: boolean) => void;
}) {
  const t = useTranslations("live.schedule");
  const [when, setWhen] = React.useState(toLocalInput(match.scheduled_at));
  const [place, setPlace] = React.useState(match.court_or_table ?? "");
  const [busy, setBusy] = React.useState(false);
  const [error, setError] = React.useState<string | null>(null);
  const listId = `places-${match.id}`;

  const save = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    const res = await moveMatch(match.id, { scheduled_at: fromLocalInput(when), court_or_table: place.trim() });
    setBusy(false);
    if (res.ok) onDone(true);
    else setError(res.error || t("moveFailed"));
  };

  return (
    <form onSubmit={save} className="mt-3 grid gap-2 border-t border-border pt-3 sm:grid-cols-[1fr_1fr_auto_auto]">
      <label className="text-xs font-semibold text-muted-foreground">
        {t("time")}
        <input
          type="datetime-local"
          value={when}
          onChange={(e) => setWhen(e.target.value)}
          className="mt-1 min-h-11 w-full rounded-lg border border-border bg-background px-3 text-sm text-foreground"
        />
      </label>
      <label className="text-xs font-semibold text-muted-foreground">
        {t("place")}
        <input
          list={listId}
          maxLength={64}
          value={place}
          onChange={(e) => setPlace(e.target.value)}
          className="mt-1 min-h-11 w-full rounded-lg border border-border bg-background px-3 text-sm text-foreground"
        />
        <datalist id={listId}>
          {places.map((p) => (
            <option key={p} value={p} />
          ))}
        </datalist>
      </label>
      <button
        type="submit"
        disabled={busy}
        className="min-h-11 self-end rounded-lg bg-primary px-4 text-sm font-semibold text-primary-foreground disabled:opacity-50"
      >
        {t("saveMove")}
      </button>
      <button
        type="button"
        onClick={() => onDone(false)}
        className="min-h-11 self-end px-2 text-sm font-semibold text-muted-foreground"
      >
        {t("cancel")}
      </button>
      {error && <p className="text-sm font-semibold text-destructive sm:col-span-4">{error}</p>}
    </form>
  );
}

function Row({
  match,
  slug,
  now,
  canMove,
  places,
  onMoved,
}: {
  match: MatchPublic;
  slug: string;
  now: number;
  canMove: boolean;
  places: string[];
  onMoved: () => void;
}) {
  const t = useTranslations("live.schedule");
  const locale = useLocale();
  const [moving, setMoving] = React.useState(false);
  const state = stateOf(match, now);
  const score = scoreSummary(match.score_payload);
  const finished = state === "finished";

  return (
    <li
      data-time={match.scheduled_at ?? ""}
      data-live={state === "live" ? "1" : undefined}
      className={cn(
        "rounded-xl border bg-card p-4 shadow-xs",
        state === "live" ? "border-red-300 dark:border-red-900" : "border-border",
        state === "cancelled" && "opacity-60",
      )}
    >
      <div className="flex flex-wrap items-start justify-between gap-3">
        <Link href={`/events/${slug}/activities/${match.module_slug}`} className="min-w-0 flex-1 hover:text-primary">
          <p className="text-xs font-semibold text-muted-foreground">
            {pickField(locale, match, "module_name")} · {pickField(locale, match, "category_name")} ·{" "}
            {pickField(locale, match, "round_label")}
          </p>
          <p className="mt-1 font-semibold">
            <span className={finished && match.winner_side === "A" ? "font-extrabold" : undefined}>
              {sideName(match.side_a_name, locale) || t("tbd")}
            </span>
            <span className="mx-2 text-muted-foreground">{t("vs")}</span>
            <span className={finished && match.winner_side === "B" ? "font-extrabold" : undefined}>
              {sideName(match.side_b_name, locale) || t("tbd")}
            </span>
          </p>
        </Link>
        <div className="flex shrink-0 flex-col items-end gap-1 text-right">
          <StateBadge state={state} />
          {score && <p className="font-mono text-sm font-bold tabular-nums">{score}</p>}
        </div>
      </div>
      <div className="mt-2 flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-muted-foreground">
        <span className="inline-flex items-center gap-1">
          <Clock className="h-3.5 w-3.5" />
          {match.scheduled_at ? clockTime(locale, match.scheduled_at) : t("timeTba")}
        </span>
        {match.court_or_table && (
          <span className="inline-flex items-center gap-1">
            <MapPin className="h-3.5 w-3.5" />
            {match.court_or_table}
          </span>
        )}
        {canMove && !finished && !moving && (
          <button
            type="button"
            onClick={() => setMoving(true)}
            className="ml-auto inline-flex min-h-9 items-center gap-1 rounded-lg border border-border px-3 font-semibold text-foreground hover:border-primary"
          >
            <MoveRight className="h-3.5 w-3.5" />
            {t("move")}
          </button>
        )}
      </div>
      {moving && (
        <MoveForm
          match={match}
          places={places}
          onDone={(changed) => {
            setMoving(false);
            if (changed) onMoved();
          }}
        />
      )}
    </li>
  );
}

/**
 * Spec 019 US3: the programme by day and time, with filters by day, activity and place, each item's
 * state, a "Now" button, and a Move form for staff (the server checks who may move a match).
 */
export function ScheduleView({ slug }: { slug: string }) {
  const t = useTranslations("live.schedule");
  const tSite = useTranslations("site.schedule");
  const locale = useLocale();
  const { session } = useAuth();
  const { bundle, loading, reload } = useFestivalBundle(slug);
  const [day, setDay] = React.useState("");
  const [activity, setActivity] = React.useState("");
  const [place, setPlace] = React.useState("");
  const [showFinished, setShowFinished] = React.useState(true);
  const listRef = React.useRef<HTMLDivElement>(null);
  const [namedPlaces, setNamedPlaces] = React.useState<string[]>([]);
  const now = Date.now();

  // The info desk's named places (Part B) are offered in the Move form.
  React.useEffect(() => {
    if (!session.has_workspace_access) return;
    let active = true;
    void fetchFestivalInfo(slug).then((res) => {
      if (active && res.ok && res.data) {
        setNamedPlaces((res.data.places ?? []).map((p) => p.name || p.name_hi || "").filter(Boolean));
      }
    });
    return () => {
      active = false;
    };
  }, [slug, session.has_workspace_access]);

  const matches = React.useMemo(
    () =>
      (bundle?.matches ?? [])
        .filter((m) => !isBye(m.score_payload))
        .sort((a, b) => {
          if (a.scheduled_at && b.scheduled_at) return a.scheduled_at.localeCompare(b.scheduled_at);
          if (a.scheduled_at) return -1;
          if (b.scheduled_at) return 1;
          return (a.round_number ?? 0) - (b.round_number ?? 0);
        }),
    [bundle],
  );

  if (!bundle) {
    return loading ? (
      <div className="h-40 animate-pulse rounded-xl border border-border bg-card" />
    ) : (
      <p className="rounded-xl border border-dashed border-border bg-card p-8 text-center text-sm text-muted-foreground">
        {tSite("empty")}
      </p>
    );
  }

  const days = Array.from(new Set(matches.map((m) => (m.scheduled_at ? dayOf(m.scheduled_at) : NO_TIME))));
  const places = Array.from(new Set(matches.map((m) => m.court_or_table).filter(Boolean) as string[])).sort();
  const activities = bundle.modules.filter((mod) => matches.some((m) => m.module_slug === mod.slug));

  const shown = matches.filter((m) => {
    const mDay = m.scheduled_at ? dayOf(m.scheduled_at) : NO_TIME;
    if (day && mDay !== day) return false;
    if (activity && m.module_slug !== activity) return false;
    if (place && m.court_or_table !== place) return false;
    if (!showFinished && stateOf(m, now) === "finished") return false;
    return true;
  });
  const groups = new Map<string, MatchPublic[]>();
  for (const m of shown) {
    const key = m.scheduled_at ? dayOf(m.scheduled_at) : NO_TIME;
    groups.set(key, [...(groups.get(key) ?? []), m]);
  }

  const jumpToNow = () => {
    const items = Array.from(listRef.current?.querySelectorAll<HTMLElement>("li[data-time]") ?? []);
    const target =
      items.find((el) => el.dataset.live) ??
      items.find((el) => el.dataset.time && Date.parse(el.dataset.time) >= Date.now() - DELAY_MS);
    target?.scrollIntoView({ behavior: "smooth", block: "center" });
  };

  const select = "min-h-11 rounded-lg border border-border bg-background px-3 text-sm";
  const performances = bundle.performances
    .filter((p) => p.status === "SCHEDULED" || p.status === "PERFORMING")
    .sort((a, b) => (a.order_number ?? 0) - (b.order_number ?? 0));

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center gap-2">
        {days.length > 1 && (
          <select aria-label={t("day")} value={day} onChange={(e) => setDay(e.target.value)} className={select}>
            <option value="">{t("allDays")}</option>
            {days.map((d) => (
              <option key={d} value={d}>
                {d === NO_TIME ? t("timeTba") : dayLabel(locale, d)}
              </option>
            ))}
          </select>
        )}
        {activities.length > 1 && (
          <select
            aria-label={t("activity")}
            value={activity}
            onChange={(e) => setActivity(e.target.value)}
            className={select}
          >
            <option value="">{t("allActivities")}</option>
            {activities.map((mod) => (
              <option key={mod.id} value={mod.slug ?? ""}>
                {pickField(locale, mod, "name")}
              </option>
            ))}
          </select>
        )}
        {places.length > 1 && (
          <select aria-label={t("place")} value={place} onChange={(e) => setPlace(e.target.value)} className={select}>
            <option value="">{t("allPlaces")}</option>
            {places.map((p) => (
              <option key={p} value={p}>
                {p}
              </option>
            ))}
          </select>
        )}
        <label className="inline-flex min-h-11 items-center gap-2 px-1 text-sm font-semibold">
          <input
            type="checkbox"
            checked={showFinished}
            onChange={(e) => setShowFinished(e.target.checked)}
            className="h-5 w-5 accent-orange-600"
          />
          {t("showFinished")}
        </label>
        <button
          type="button"
          onClick={jumpToNow}
          className="ml-auto inline-flex min-h-11 items-center gap-1.5 rounded-full bg-primary px-4 text-sm font-bold text-primary-foreground"
        >
          <Clock className="h-4 w-4" />
          {t("now")}
        </button>
      </div>

      <div ref={listRef} className="space-y-6">
        {shown.length === 0 && performances.length === 0 && (
          <p className="rounded-xl border border-dashed border-border bg-card p-8 text-center text-sm text-muted-foreground">
            {matches.length ? t("noneMatch") : tSite("empty")}
          </p>
        )}
        {Array.from(groups.entries()).map(([key, list]) => (
          <section key={key} className="space-y-3">
            <h2 className="font-heading text-lg font-bold">{key === NO_TIME ? t("timeTba") : dayLabel(locale, key)}</h2>
            <ul className="space-y-3">
              {list.map((m) => (
                <Row
                  key={m.id}
                  match={m}
                  slug={slug}
                  now={now}
                  canMove={session.has_workspace_access}
                  places={Array.from(new Set([...namedPlaces, ...places]))}
                  onMoved={reload}
                />
              ))}
            </ul>
          </section>
        ))}
        {performances.length > 0 && !activity && !place && (
          <section className="space-y-3">
            <h2 className="font-heading text-lg font-bold">{tSite("stage")}</h2>
            <ul className="space-y-3">
              {performances.map((p) => {
                const mod = bundle.modules.find(
                  (x) => bundle.categories.find((c) => c.id === p.category_id)?.module_id === x.id,
                );
                const cat = bundle.categories.find((c) => c.id === p.category_id);
                return (
                  <li key={p.id} className="flex items-center justify-between gap-3 rounded-xl border border-border bg-card p-4">
                    <div className="min-w-0">
                      <p className="text-xs font-semibold text-muted-foreground">
                        {pickField(locale, mod, "name")} · {pickField(locale, cat, "name")}
                      </p>
                      <p className="mt-1 font-semibold">
                        <span className="mr-2 font-mono text-xs text-muted-foreground">#{p.order_number}</span>
                        {p.performer_name}
                        {p.title_or_topic ? ` — ${p.title_or_topic}` : ""}
                      </p>
                    </div>
                    <StateBadge state={itemState({ status: p.status })} />
                  </li>
                );
              })}
            </ul>
          </section>
        )}
      </div>
    </div>
  );
}
