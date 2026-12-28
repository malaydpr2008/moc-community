"use client";

import { ChevronRight } from "lucide-react";
import { useSearchParams } from "next/navigation";
import { useLocale, useTranslations } from "next-intl";
import * as React from "react";

import { Go, Nothing, OpenRow, PageHead, PART, Rows, Waits } from "@/components/domain/event-desk/bits";
import { useEventDesk } from "@/components/domain/event-desk/use-event-desk";
import { EventPapers } from "@/components/domain/events/papers/event-papers";
import { GamePapers } from "@/components/domain/events/papers/game-papers";
import { papersHref, readPapers, type EventPaper } from "@/lib/events/papers";
import { Link } from "@/i18n/routing";
import { pickField } from "@/lib/pick";
import { cn } from "@/lib/utils";

/** Papers that were made before spec 081 and print from a page of their own. */
const OTHER = {
  checkin: (slug: string) => `/work/events/${slug}/print-checkin`,
  names: (slug: string) => `/events/${slug}/participants/print`,
  scorers: (slug: string) => `/work/events/${slug}/print-match-codes`,
  whatsapp: (slug: string) => `/work/events/${slug}/print-whatsapp`,
  photos: (slug: string) => `/work/events/${slug}/print-photo-code`,
  honors: (slug: string) => `/work/events/${slug}/print-honors`,
};

/** By when a paper is needed, not by what it is called. */
const PARTS: { key: "entries" | "day" | "wall" | "after"; rows: (EventPaper | keyof typeof OTHER)[] }[] = [
  { key: "entries", rows: ["signup", "late", "names", "checkin"] },
  { key: "day", rows: ["schedule", "scorers"] },
  { key: "wall", rows: ["codes", "whatsapp", "photos"] },
  { key: "after", rows: ["winners", "honors"] },
];

function AllPapers() {
  const t = useTranslations("papers");
  const locale = useLocale();
  const { slug, festival } = useEventDesk();
  React.useEffect(() => {
    // In new browsers scrollTo gives something back, which React would take for a clean-up.
    window.scrollTo(0, 0);
  }, []);
  const games = festival?.modules ?? [];
  return (
    <div className="space-y-7">
      <PageHead title={t("title")} sub={t("sub")} />
      {games.length > 0 && (
        <section className="space-y-2.5">
          <h2 className={PART}>{t("part.games")}</h2>
          <p className="text-muted-foreground">{t("partSub.games")}</p>
          <ul className="grid grid-cols-2 gap-2 sm:grid-cols-3 xl:grid-cols-4">
            {games.map((g) => (
              <li key={g.id}>
                <Link
                  href={papersHref(slug, { game: g.slug })}
                  className="flex min-h-14 items-center gap-1 rounded-[10px] border border-stone-400 bg-card py-1.5 pl-3 pr-1.5 text-[17px] font-bold leading-5 hover:border-primary focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring dark:border-stone-600"
                >
                  <span className="min-w-0 flex-1 break-words">{pickField(locale, g, "name")}</span>
                  <ChevronRight className="h-5 w-5 shrink-0 text-muted-foreground" aria-hidden="true" />
                </Link>
              </li>
            ))}
          </ul>
        </section>
      )}
      <div className="grid gap-x-10 gap-y-7 lg:grid-cols-2">
        {PARTS.map(({ key, rows }) => (
          <section key={key} className="space-y-1">
            <h2 className={PART}>{t(`part.${key}`)}</h2>
            <Rows className={cn("border-y border-border")}>
              {rows.map((row) => (
                <OpenRow key={row} href={row in OTHER ? OTHER[row as keyof typeof OTHER](slug) : papersHref(slug, { paper: row as EventPaper })} title={t(`row.${row}`)}>
                  {t(`rowSub.${row}`)}
                </OpenRow>
              ))}
            </Rows>
          </section>
        ))}
      </div>
    </div>
  );
}

/** Spec 081: first a short list, then only the papers that somebody asks for. */
export function PapersPage() {
  const t = useTranslations("papers");
  const tDesk = useTranslations("desk");
  const { festival, may } = useEventDesk();
  const view = readPapers(useSearchParams());
  if (festival === undefined) return <Waits />;
  if (festival === null) {
    return (
      <div className="space-y-4">
        <Nothing>{tDesk("notFound")}</Nothing>
        <Go href="/work/events">{tDesk("allEvents")}</Go>
      </div>
    );
  }
  // Some papers have phone numbers. The server refuses too.
  if (!may.manage) return <Nothing>{t("denied")}</Nothing>;
  if (view.paper) return <EventPapers key={view.paper} paper={view.paper} view={view} />;
  const game = festival.modules.find((m) => m.slug === view.game);
  return game ? <GamePapers key={game.id} game={game} view={view} /> : <AllPapers />;
}
