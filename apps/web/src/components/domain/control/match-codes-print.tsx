"use client";

import { ArrowLeft, Printer } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import * as React from "react";

import { MatchCode } from "@/components/domain/control/match-code";
import { useEventSchedule } from "@/components/domain/event-site/use-event-schedule";
import { useFestivalBundle } from "@/components/domain/event-site/use-festival-bundle";
import { BUTTON, DARK, LINE } from "@/components/domain/news/bits";
import { DocumentHeader } from "@/components/domain/events/document-header";
import { NOTHING_BOX, PAGE_TITLE } from "@/components/domain/site/plain-list";
import { Link } from "@/i18n/routing";
import { bigDate, timeInWords } from "@/lib/events/event-home";
import { canWaitFor, dateOfDay, dayItems } from "@/lib/events/schedule-day";
import { cn } from "@/lib/utils";
import { LoadingBox } from "@/components/ui/loading-box";

/** One card for each match of the schedule, to lie on the table of its court. The code gives no right by itself. */
export function MatchCodesPrint({ slug }: { slug: string }) {
  const t = useTranslations("matchCode.print");
  const locale = useLocale();
  const { data, loading } = useEventSchedule(slug);
  const { bundle, loading: loadingMatches } = useFestivalBundle(slug);
  const items = React.useMemo(
    () => (data && bundle ? dayItems(locale, data.tracks, bundle).filter((i) => canWaitFor(i) && i.entryIds.length === 2) : []),
    [data, bundle, locale],
  );
  const days = [...new Set(items.map((i) => i.day))].sort((a, b) => a - b);
  const start = bundle?.festival.start_date;
  const dayName = (day: number) => {
    const iso = start ? dateOfDay(start, day) : "";
    const date = iso ? bigDate(locale, iso, iso) : null;
    return date ? `${date.days} ${date.month}` : "";
  };

  return (
    <div className="mx-auto max-w-4xl space-y-5 pb-10 print:max-w-none print:space-y-0 print:p-0">
      <header className="space-y-3 print:hidden">
        <h1 className={PAGE_TITLE}>{t("title")}</h1>
        <p className="text-muted-foreground">{t("hint")}</p>
        <div className="grid gap-2 sm:grid-cols-2">
          <button type="button" disabled={!items.length} onClick={() => window.print()} className={cn(BUTTON, DARK, "disabled:opacity-50")}>
            <Printer className="h-5 w-5 shrink-0" aria-hidden="true" />
            {t("print")}
          </button>
          <Link href={`/events/${slug}/schedule?scorer=free`} className={cn(BUTTON, LINE)}>
            <ArrowLeft className="h-5 w-5 shrink-0" aria-hidden="true" />
            {t("back")}
          </Link>
        </div>
      </header>
      {items.length === 0 &&
        (loading || loadingMatches ? (
          <LoadingBox className="h-64 rounded-xl bg-secondary print:hidden" />
        ) : (
          <p className={NOTHING_BOX}>{t("none")}</p>
        ))}
      {days.map((day, n) => (
        <section key={day} className={cn("space-y-3", n > 0 && "print:break-before-page")}>
          <DocumentHeader slug={slug} lang={locale === "hi" ? "hi" : "en"} className="hidden print:flex" />
          <h2 className="font-heading text-xl font-bold">{dayName(day)}</h2>
          <ul className="grid gap-3 sm:grid-cols-2 print:grid-cols-2">
            {items
              .filter((i) => i.day === day)
              .map((i) => (
                <li
                  key={i.id}
                  className="flex break-inside-avoid items-center gap-3 rounded-xl border border-border bg-white p-3 text-black print:border-black"
                >
                  <MatchCode itemId={String(i.matchId)} label={`${t("scan")}: ${i.title}, ${i.detail}`} className="w-32 shrink-0 print:w-[34mm]" />
                  <p className="min-w-0 flex-1 break-words leading-5">
                    <strong className="block text-[17px]">{i.title}</strong>
                    <span className="block">{i.detail}</span>
                    <span className="block font-semibold">
                      {[i.place, i.start ? timeInWords(locale, i.start) : ""].filter(Boolean).join(" · ")}
                    </span>
                    <span className="mt-1 block">{t("scan")}</span>
                  </p>
                </li>
              ))}
          </ul>
        </section>
      ))}
    </div>
  );
}
