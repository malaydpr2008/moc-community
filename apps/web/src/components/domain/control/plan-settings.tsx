"use client";

import type { PlanGame, PlanGameSettings, PlanSettings } from "@moc-community/api-client";
import { ChevronDown, Minus, Plus } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import * as React from "react";

import { CARD, H2 } from "@/components/domain/control/bits";
import { INPUT, LINE } from "@/components/domain/news/bits";
import { Switch } from "@/components/ui/switch";
import { changeDay, lenders, MOST_MINUTES, MOST_PLACES, stepMinutes, stepRest, toggleDay } from "@/lib/day-plan";
import { formatDate } from "@/lib/events/dates";
import { dateOfDay } from "@/lib/events/schedule-day";
import { cn } from "@/lib/utils";

const PLACES = ["COURT", "TABLE", "BOARD", "GROUND", "STAGE"] as const;

function Hours({ start, end, name, onChange }: { start: string; end: string; name: string; onChange: (c: { start?: string; end?: string }) => void }) {
  const t = useTranslations("dayPlan");
  return (
    <div className="grid grid-cols-2 gap-2">
      {(["start", "end"] as const).map((key) => (
        <label key={key} className="min-w-0 space-y-1">
          <span className="text-muted-foreground">{t(key === "start" ? "from" : "to")}</span>
          <input
            type="time"
            aria-label={`${name}: ${t(key === "start" ? "from" : "to")}`}
            value={key === "start" ? start : end}
            onChange={(e) => onChange({ [key]: e.target.value })}
            className={cn(INPUT, "h-13 min-w-0 px-2")}
          />
        </label>
      ))}
    </div>
  );
}

export function HoursCard({ settings, firstDay, onChange }: { settings: PlanSettings; firstDay: string; onChange: (s: PlanSettings) => void }) {
  const t = useTranslations("dayPlan");
  const locale = useLocale();
  const { lunch } = settings;
  return (
    <section className={cn(CARD, "space-y-4")}>
      <h2 className={H2}>{t("hours")}</h2>
      {settings.days.map((d, i) => {
        const name = t("dayDate", { day: i + 1, date: formatDate(locale, dateOfDay(firstDay, i + 1), false) });
        return (
          <div key={i} className="space-y-1">
            <h3 className="font-semibold">{name}</h3>
            <Hours {...d} name={name} onChange={(c) => onChange(changeDay(settings, i + 1, c))} />
          </div>
        );
      })}
      <div className="space-y-1">
        <div className="flex min-h-12 items-center justify-between gap-3">
          <h3 className="font-semibold">{t("lunch")}</h3>
          <Switch
            checked={Boolean(lunch)}
            aria-label={t("lunch")}
            onCheckedChange={(on) => onChange({ ...settings, lunch: on ? { start: "13:00", end: "14:00" } : null })}
          />
        </div>
        {lunch && <Hours {...lunch} name={t("lunch")} onChange={(c) => onChange({ ...settings, lunch: { ...lunch, ...c } })} />}
      </div>
    </section>
  );
}

/** Minus, a number that can also be typed, and plus. */
function Stepper({ label, about, value, min, max, step, onChange }: { label: string; about: string; value: number; min: number; max: number; step: (now: number, up: boolean) => number; onChange: (n: number) => void }) {
  const t = useTranslations("dayPlan");
  const [typed, setTyped] = React.useState<string | null>(null);
  const button = (up: boolean) => (
    <button
      type="button"
      aria-label={t(up ? "more" : "less", { what: `${about}, ${label}` })}
      disabled={up ? value >= max : value <= min}
      onClick={() => onChange(step(value, up))}
      className={cn(LINE, "inline-flex h-12 w-12 shrink-0 items-center justify-center rounded-[10px] disabled:opacity-40 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring")}
    >
      {up ? <Plus className="h-5 w-5" aria-hidden="true" /> : <Minus className="h-5 w-5" aria-hidden="true" />}
    </button>
  );
  return (
    <div className="flex items-center justify-between gap-2">
      <span className="min-w-0 break-words leading-6">{label}</span>
      <div className="flex shrink-0 items-center gap-1.5">
        {button(false)}
        <input
          inputMode="numeric"
          aria-label={`${about}, ${label}`}
          value={typed ?? String(value)}
          onChange={(e) => {
            const text = e.target.value.replace(/\D/g, "").slice(0, 3);
            setTyped(text);
            const n = Number(text);
            if (text && n >= min && n <= max) onChange(n);
          }}
          onBlur={() => setTyped(null)}
          className={cn(INPUT, "h-12 w-14 px-1 text-center font-bold tabular-nums")}
        />
        {button(true)}
      </div>
    </div>
  );
}

export function PlanGameCard({
  game,
  mine,
  settings,
  firstDay,
  nameOf,
  onChange,
}: {
  game: PlanGame;
  mine: PlanGameSettings;
  settings: PlanSettings;
  firstDay: string;
  nameOf: (id: string) => string;
  onChange: (change: Partial<PlanGameSettings>) => void;
}) {
  const t = useTranslations("dayPlan");
  const locale = useLocale();
  const name = nameOf(game.id);
  const others = lenders(settings, game.id);
  const select = cn(INPUT, "h-13");
  return (
    <li className={CARD}>
      <div>
        <h2 className={cn(H2, "break-words")}>{name}</h2>
        <p className="text-muted-foreground">
          {t(game.on_stage ? "performances" : "matches", { count: game.items })}
          {game.guessed > 0 && ` · ${t("guessed")}`}
        </p>
      </div>
      {mine.same_as ? (
        <p>{t("sharesWith", { game: nameOf(mine.same_as) })}</p>
      ) : (
        <Stepper label={t(`many.${mine.place}`)} about={name} value={mine.count} min={1} max={MOST_PLACES} step={(n, up) => n + (up ? 1 : -1)} onChange={(count) => onChange({ count })} />
      )}
      <Stepper label={t(game.on_stage ? "minutesStage" : "minutes")} about={name} value={mine.minutes} min={1} max={MOST_MINUTES} step={stepMinutes} onChange={(minutes) => onChange({ minutes })} />
      {settings.days.length > 1 && (
        <div role="group" aria-label={`${name}, ${t("days")}`} className="grid grid-cols-2 gap-2">
          {settings.days.map((_, i) => {
            const on = mine.days.includes(i + 1);
            return (
              <button
                key={i}
                type="button"
                aria-pressed={on}
                onClick={() => onChange({ days: toggleDay(mine.days, i + 1) })}
                className={cn(
                  "min-h-12 rounded-[10px] border px-2 font-semibold focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring",
                  on ? "border-foreground bg-foreground text-background" : "border-stone-400 bg-card dark:border-stone-600",
                )}
              >
                {formatDate(locale, dateOfDay(firstDay, i + 1), false)}
              </button>
            );
          })}
        </div>
      )}
      <details className="group">
        <summary aria-label={`${t("moreSettings")}: ${name}`} className="flex min-h-12 cursor-pointer list-none items-center gap-1.5 font-semibold text-primary [&::-webkit-details-marker]:hidden">
          {t("moreSettings")}
          <ChevronDown className="h-5 w-5 transition-transform group-open:rotate-180" aria-hidden="true" />
        </summary>
        <div className="space-y-3 pt-1">
          <Stepper label={t("rest")} about={name} value={mine.rest} min={0} max={180} step={stepRest} onChange={(rest) => onChange({ rest })} />
          <label className="block space-y-1">
            <span>{t("notBefore")}</span>
            <input type="time" aria-label={`${name}, ${t("notBefore")}`} value={mine.start ?? ""} onChange={(e) => onChange({ start: e.target.value || null })} className={select} />
          </label>
          {!mine.same_as && (
            <label className="block space-y-1">
              <span>{t("kind")}</span>
              <select aria-label={`${name}, ${t("kind")}`} value={mine.place} onChange={(e) => onChange({ place: e.target.value as PlanGameSettings["place"] })} className={select}>
                {PLACES.map((p) => (
                  <option key={p} value={p}>
                    {t(`one.${p}`)}
                  </option>
                ))}
              </select>
            </label>
          )}
          {others.length > 0 && (
            <label className="block space-y-1">
              <span>{t("share")}</span>
              <select aria-label={`${name}, ${t("share")}`} value={mine.same_as ?? ""} onChange={(e) => onChange({ same_as: e.target.value || null })} className={select}>
                <option value="">{t("shareNone")}</option>
                {others.map((id) => (
                  <option key={id} value={id}>
                    {nameOf(id)}
                  </option>
                ))}
              </select>
            </label>
          )}
        </div>
      </details>
    </li>
  );
}
