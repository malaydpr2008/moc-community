"use client";

import type { NewsPerson, NewsRead } from "@moc-community/api-client";
import { CalendarDays, Check, ChevronRight, MapPin } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import * as React from "react";

import { Link } from "@/i18n/routing";
import { linkHref } from "@/lib/events/coverage-api";
import { dayAndTime } from "@/lib/events/event-home";
import { groupTitle } from "@/lib/events/news";
import { pickField } from "@/lib/pick";
import { cn } from "@/lib/utils";

const RING = "focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-ring";
const TITLE = "font-heading text-[19px] font-bold";

/** Every box ends with the way to more of it. */
function Box({ title, href, more, children }: { title: string; href: string; more: string; children: React.ReactNode }) {
  return (
    <section className="overflow-hidden rounded-xl border border-border">
      <div className="space-y-2.5 p-4">
        <h2 className={TITLE}>{title}</h2>
        {children}
      </div>
      <Link href={href} className={cn("flex min-h-13 items-center justify-between gap-3 border-t border-border px-4 py-2 text-[17px] font-semibold hover:text-primary", RING)}>
        {more}
        <ChevronRight className="h-5 w-5 shrink-0 text-muted-foreground" aria-hidden="true" />
      </Link>
    </section>
  );
}

/** A name leads to the page of whoever takes part alone. */
function Person({ slug, person, strong = false, mark }: { slug: string; person: NewsPerson; strong?: boolean; mark?: React.ReactNode }) {
  const locale = useLocale();
  const name = pickField(locale, person, "name");
  const village = pickField(locale, person, "village");
  return (
    <div className="flex min-h-11 items-center gap-3">
      {mark}
      <span className={cn("min-w-0 flex-1 break-words leading-6", strong ? "text-[18px] font-bold" : "text-[17px] font-medium")}>
        {person.number ? (
          <Link href={`/events/${slug}/people/${person.number}`} className={cn("inline-flex min-h-11 items-center rounded-md hover:text-primary", RING)}>
            {name}
          </Link>
        ) : (
          name
        )}
      </span>
      {village && <span className="max-w-[40%] break-words text-right text-muted-foreground">{village}</span>}
    </div>
  );
}

function Rank({ rank }: { rank: number }) {
  return (
    <span
      className={cn(
        "flex h-8 w-8 shrink-0 items-center justify-center rounded-full border-2 border-primary font-heading font-extrabold",
        rank === 1 ? "bg-primary text-primary-foreground" : "text-primary",
      )}
    >
      {rank}
    </span>
  );
}

/** When and where something is that has not begun, or that it is on now. */
export function WhenAndWhere({ at, place, onNow = false }: { at: string | null; place: string; onNow?: boolean }) {
  const t = useTranslations("eventHome");
  const locale = useLocale();
  if (!at && !place && !onNow) return null;
  return (
    <p className="space-y-1 text-[17px] font-semibold">
      {(onNow || at) && (
        <span className="flex items-start gap-2">
          {onNow ? (
            <span aria-hidden="true" className="mx-1 mt-1.5 h-3 w-3 shrink-0 rounded-full bg-primary" />
          ) : (
            <CalendarDays className="mt-0.5 h-5 w-5 shrink-0 text-primary" aria-hidden="true" />
          )}
          {onNow ? t("onNow") : at && dayAndTime(locale, at)}
        </span>
      )}
      {place && (
        <span className="flex items-start gap-2">
          <MapPin className="mt-0.5 h-5 w-5 shrink-0 text-primary" aria-hidden="true" />
          {place}
        </span>
      )}
    </p>
  );
}

/** What the site knows about it now: the words of a story can get old, this does not. Nobody types it. */
export function StoryFacts({ slug, post }: { slug: string; post: NewsRead }) {
  const t = useTranslations("news");
  const tCards = useTranslations("cards");
  const locale = useLocale();
  const { match, winners, entry, programme, day } = post.facts;
  const about = (one: { game: string; game_hi: string; group: string; group_hi: string }) =>
    [pickField(locale, one, "game"), pickField(locale, one, "group")].filter(Boolean).join(", ");
  const game = post.game_slug ? `/events/${slug}/activities/${post.game_slug}` : `/events/${slug}`;
  const over = match?.status === "COMPLETED" || match?.status === "WALKOVER";
  // Below the headline of what has not begun it stands already.
  const said = post.begins_at !== null;

  return (
    <>
      {match && (
        <Box title={[about(match), pickField(locale, match, "round_label")].filter(Boolean).join(", ")} href={`/events/${slug}/matches/${match.id}`} more={t("seeMatch")}>
          <div>
            {match.sides.map((side, i) => (
              <Person
                key={i}
                slug={slug}
                person={side}
                strong={side.won}
                mark={
                  over && (
                    <span className="flex w-6 shrink-0 justify-center">
                      {side.won && <Check className="h-6 w-6 text-primary" strokeWidth={3} aria-label={t("won")} />}
                    </span>
                  )
                }
              />
            ))}
          </div>
          {match.score && <p className="text-[18px] font-bold tabular-nums">{match.score}</p>}
          {match.words && <p>{match.words}</p>}
          {!said && <WhenAndWhere at={match.at} place={pickField(locale, match, "place")} onNow={match.status === "IN_PROGRESS"} />}
        </Box>
      )}
      {winners && (
        <Box title={`${t("winners")}: ${about(winners)}`} href={linkHref(slug, "winners", winners.category_id)} more={t("seeWinners")}>
          <div>
            {winners.places.map((one, i) => (
              <Person key={i} slug={slug} person={one} strong={one.rank === 1} mark={<Rank rank={one.rank} />} />
            ))}
          </div>
        </Box>
      )}
      {entry && !winners && (
        <Box title={about(entry)} href={game} more={t("seeGame", { game: pickField(locale, entry, "game") })}>
          <Person slug={slug} person={entry} strong mark={entry.rank ? <Rank rank={entry.rank} /> : undefined} />
          {entry.rank && <p>{tCards("place", { rank: entry.rank })}</p>}
        </Box>
      )}
      {programme && !said && (
        <Box title={t("whenAndWhere")} href={game} more={t("seeGame", { game: pickField(locale, post, "game") })}>
          <WhenAndWhere at={programme.at} place={pickField(locale, programme, "place")} onNow={programme.on_now} />
        </Box>
      )}
      {day && day.winners.length > 0 && (
        <section>
          <h2 className={TITLE}>{t("winners")}</h2>
          <ul className="divide-y divide-border">
            {day.winners.map((group) => (
              <li key={group.category_id}>
                <Link href={linkHref(slug, "winners", group.category_id)} className={cn("group flex min-h-14 items-center gap-3 py-2", RING)}>
                  <span className="min-w-0 flex-1 break-words">
                    <span className="block text-muted-foreground">{groupTitle(group, locale)}</span>
                    <span className="block text-[17px] font-bold leading-6 group-hover:text-primary">
                      {group.first.map((one) => pickField(locale, one, "name")).join(", ")}
                    </span>
                  </span>
                  <ChevronRight className="h-5 w-5 shrink-0 text-muted-foreground" aria-hidden="true" />
                </Link>
              </li>
            ))}
          </ul>
        </section>
      )}
    </>
  );
}
