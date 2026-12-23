"use client";

import type { DayPlan, PlanClash, PlanWhat } from "@moc-community/api-client";
import { Check, ChevronDown } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import * as React from "react";

import { CARD, H2 } from "@/components/domain/control/bits";
import { DONE, PROBLEM } from "@/components/domain/news/bits";
import { inHours } from "@/lib/day-plan";
import { sideName } from "@/lib/draw";
import { formatDate } from "@/lib/events/dates";
import { dayAndTime, timeInWords } from "@/lib/events/event-home";
import { dateOfDay } from "@/lib/events/schedule-day";
import { pickField } from "@/lib/pick";
import { cn } from "@/lib/utils";

const FIRST = 5;

function useWhat() {
  const t = useTranslations("dayPlan");
  const locale = useLocale();
  return (w: PlanWhat) => ({
    group: [pickField(locale, w, "game"), pickField(locale, w, "group"), pickField(locale, w, "round")].filter(Boolean).join(", "),
    sides: w.side_a && w.side_b ? t("versus", { a: sideName(w.side_a, locale), b: sideName(w.side_b, locale) }) : "",
  });
}

function Good({ children }: { children: React.ReactNode }) {
  return (
    <p className={cn(DONE, "flex items-center gap-2.5")}>
      <Check className="h-5 w-5 shrink-0" strokeWidth={3} aria-hidden="true" />
      <span className="min-w-0">{children}</span>
    </p>
  );
}

/** Who is needed in two places, with both of them. */
export function ClashList({ rows, title, none }: { rows: readonly PlanClash[]; title: string; none?: string }) {
  const t = useTranslations("dayPlan");
  const locale = useLocale();
  const what = useWhat();
  const [all, setAll] = React.useState(false);
  if (rows.length === 0) return none ? <Good>{none}</Good> : null;
  return (
    <div className="space-y-2">
      <p className={PROBLEM}>{title}</p>
      <ul className="divide-y divide-border">
        {(all ? rows : rows.slice(0, FIRST)).map((c) => (
          <li key={`${c.name}:${c.first.id}:${c.second.id}`} className="space-y-0.5 py-2.5">
            <strong className="block break-words">
              {[pickField(locale, c, "name"), pickField(locale, c, "village_unit")].filter(Boolean).join(", ")}
            </strong>
            {[c.first, c.second].map((w) => (
              <span key={w.id} className="block break-words leading-6">
                {dayAndTime(locale, w.start)}: {what(w).group}
              </span>
            ))}
            <span className="block text-muted-foreground">{c.gap < 0 ? t("same") : t("shortRest", { n: c.gap })}</span>
          </li>
        ))}
      </ul>
      {rows.length > FIRST && !all && (
        <button type="button" onClick={() => setAll(true)} className="min-h-12 font-semibold text-primary underline underline-offset-4">
          {t("showAll", { n: rows.length })}
        </button>
      )}
    </div>
  );
}

export function PlanResult({ plan }: { plan: DayPlan }) {
  const t = useTranslations("dayPlan");
  const locale = useLocale();
  const what = useWhat();
  const nameOf = (o: { name: string; name_hi: string }) => pickField(locale, o, "name");
  const games = plan.games.filter((g) => g.items > 0);
  const late = games.filter((g) => g.late > 0);
  const date = (day: number) => formatDate(locale, dateOfDay(plan.first_day, day), false);
  const long = (minutes: number) => {
    const { hours, minutes: rest } = inHours(minutes);
    return [hours && t("h", { n: hours }), rest && t("min", { n: rest })].filter(Boolean).join(" ");
  };
  return (
    <>
      {late.length === 0 ? (
        <Good>{t("allFits")}</Good>
      ) : (
        <div className={cn(PROBLEM, "space-y-2")}>
          <p>{t("notAllFits")}</p>
          <ul className="list-disc space-y-1 pl-5">
            {late.map((g) => (
              <li key={g.id} className="break-words">
                {t("tooLate", { game: nameOf(g), count: g.late, long: long(g.over) })}
              </li>
            ))}
          </ul>
          <p className="font-normal">{t("whatHelps")}</p>
        </div>
      )}
      <ClashList rows={plan.clashes} title={t("clash", { count: plan.clashes.length })} none={t("noClash")} />
      <section className={CARD}>
        <h2 className={H2}>{t("ends")}</h2>
        <ul className="divide-y divide-border">
          {games.map((g) => (
            <li key={g.id} className="py-2.5">
              <strong className="block break-words">{nameOf(g)}</strong>
              {g.ends.map((e) => (
                <span key={e.day} className="block">
                  {t("until", { date: date(e.day), time: timeInWords(locale, e.at) })}
                </span>
              ))}
              {g.guessed > 0 && <span className="block text-muted-foreground">{t("guessedLong")}</span>}
            </li>
          ))}
        </ul>
      </section>
      {plan.days.map((d) => (
        <section key={d.day} className={CARD}>
          <h2 className={H2}>{t("dayDate", { day: d.day, date: date(d.day) })}</h2>
          {d.places.length === 0 && <p className="text-muted-foreground">{t("nothing")}</p>}
          {d.places.map((p) => {
            const names = [...new Set(p.items.map((i) => pickField(locale, i, "game")))];
            return (
              <details key={p.key} className="group border-t border-border first-of-type:border-t-0">
                <summary className="flex min-h-14 cursor-pointer list-none items-center gap-2 py-2 [&::-webkit-details-marker]:hidden">
                  <span className="min-w-0 flex-1">
                    <strong className="block break-words">{[names.join(", "), nameOf(p)].join(" · ")}</strong>
                    <span className="text-muted-foreground">
                      {t("span", { from: timeInWords(locale, p.items[0]?.start ?? ""), to: timeInWords(locale, p.items.at(-1)?.end ?? "") })}
                    </span>
                  </span>
                  <ChevronDown className="h-5 w-5 shrink-0 transition-transform group-open:rotate-180" aria-hidden="true" />
                </summary>
                <ol className="space-y-2.5 pb-3">
                  {p.items.map((i) => {
                    const { group, sides } = what(i);
                    return (
                      <li key={i.id} className="break-words leading-6">
                        <span className={cn("font-semibold", i.over && "text-destructive")}>
                          {timeInWords(locale, i.start)}
                          {i.over && ` · ${t("afterHours")}`}
                        </span>
                        <span className="block">{sides || group}</span>
                        {sides && <span className="block text-muted-foreground">{group}</span>}
                      </li>
                    );
                  })}
                </ol>
              </details>
            );
          })}
        </section>
      ))}
      {plan.maybe_count > 0 && (
        <details className={cn(CARD, "group")}>
          <summary className="flex min-h-12 cursor-pointer list-none items-center gap-2 font-semibold [&::-webkit-details-marker]:hidden">
            <span className="min-w-0 flex-1">{t("maybe", { count: plan.maybe_count })}</span>
            <ChevronDown className="h-5 w-5 shrink-0 transition-transform group-open:rotate-180" aria-hidden="true" />
          </summary>
          <p className="text-muted-foreground">{t("maybeHint")}</p>
          <ul className="divide-y divide-border">
            {plan.maybe.map((c) => (
              <li key={`${c.name}:${c.first.id}:${c.second.id}`} className="py-2.5">
                <strong className="block break-words">{nameOf(c)}</strong>
                {[c.first, c.second].map((w) => (
                  <span key={w.id} className="block break-words leading-6">
                    {dayAndTime(locale, w.start)}: {what(w).group}
                  </span>
                ))}
              </li>
            ))}
          </ul>
        </details>
      )}
    </>
  );
}
