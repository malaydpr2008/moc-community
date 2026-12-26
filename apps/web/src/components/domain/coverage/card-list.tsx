"use client";

import type { CoverageCard, CoveragePhoto, EntryPhoto } from "@moc-community/api-client";
import { useLocale, useTranslations } from "next-intl";
import * as React from "react";

import { useAuth } from "@/components/domain/auth-provider";
import { useView } from "@/components/domain/control/use-view";
import { Box, Card, OUTLINED, type Around } from "@/components/domain/coverage/cards";
import { useCoverage, type CoveragePlace } from "@/components/domain/coverage/use-coverage";
import { PhotoView } from "@/components/domain/photos/photo-view";
import { LoadingBox } from "@/components/ui/loading-box";
import { Link } from "@/i18n/routing";
import { orOffline } from "@/lib/connection";
import { dayInWords } from "@/lib/event-desk";
import { withExtras, type Extra } from "@/lib/events/coverage";
import { linkHref } from "@/lib/events/coverage-api";
import { photoProblem } from "@/lib/events/entry-photos";
import { reportEntryPhoto } from "@/lib/events/entry-photos-api";
import { eventDay } from "@/lib/events/dates";
import { programmeOf } from "@/lib/events/link-words";
import { choosesPhotos, leadsEvent } from "@/lib/leads";
import { pickField } from "@/lib/pick";
import { cn } from "@/lib/utils";

/** The next cards are asked for so many pixels before somebody reaches them. */
const AHEAD = "1200px 0px";

export interface ListEvent {
  id: string;
  slug: string;
  title: string;
  venue: string;
  /** "Day 1 of 2", or before and after the event its dates. */
  day: string;
  /** False for a test event: only staff can open it. */
  published: boolean;
  schedule: boolean;
  /** False before the event: a site admin shows the coverage early. */
  begun: boolean;
  /** Nothing new comes any more. */
  over: boolean;
}

type List = ReturnType<typeof useCoverage>;

/** Cards, each complete, and the photo that somebody opens over the page. */
export function Cards({
  cards,
  event,
  now,
  hide,
  head,
  row = cards.map((_, i) => i),
  extra,
  eager = false,
  linked = false,
}: {
  cards: CoverageCard[];
  event: ListEvent;
  now: number;
  /** Takes a photo off the screen that this person has reported, removed or taken off the front page. */
  hide: (photo: string) => void;
  /** Stands above the first card, below others that come before it. */
  head?: React.ReactNode;
  /** The order, with the other cards between them. */
  row?: readonly (number | Extra)[];
  extra?: (name: Extra) => React.ReactNode;
  /** The first photo may be on the first screen. */
  eager?: boolean;
  /** The card of a link: its photo stands there also when it is not on the front page. */
  linked?: boolean;
}) {
  const t = useTranslations("coverage");
  const tPhotos = useTranslations("photos");
  const tFind = useTranslations("findMatch");
  const locale = useLocale();
  const { session } = useAuth();
  const view = useView(true);
  const [problem, setProblem] = React.useState<Around["problem"]>(null);
  const leads = leadsEvent(session, event.id);
  const chooses = choosesPhotos(session, event.id);

  const opened = view.name === "photo" ? cards.find((c) => c.photos.some((p) => p.id === view.id)) : undefined;
  const programme = opened ? programmeOf(opened, locale) : "";
  const show = (id: string | null) => (id === null ? view.close() : opened ? view.swap(`photo/${id}`) : view.open(`photo/${id}`));

  const report = async (photo: CoveragePhoto) => {
    if (!window.confirm(tPhotos("confirmReport"))) return;
    const res = await orOffline(reportEntryPhoto(photo.id));
    if (res.ok) hide(photo.id);
    setProblem(res.ok ? null : { id: photo.id, words: tPhotos(`problem.${photoProblem(res.status, res.errorBody?.code)}`) });
  };

  const around: Around = {
    slug: event.slug,
    title: event.title,
    now,
    signedIn: session.authenticated,
    shares: event.published,
    problem,
    openPhoto: show,
    photoButton: chooses ? tFind("manage") : t("report"),
    onPhotoButton: (photos) => (chooses || photos.length > 1 ? show(photos[0].id) : void report(photos[0])),
  };

  return (
    <>
      {row.map((name) =>
        typeof name === "number" ? (
          <React.Fragment key={cards[name].key}>
            {name === 0 && head}
            <Card card={cards[name]} first={eager && name === 0} around={around} />
          </React.Fragment>
        ) : (
          <React.Fragment key={name}>{extra?.(name)}</React.Fragment>
        ),
      )}
      <PhotoView
        slug={event.slug}
        name=""
        photos={(opened?.photos ?? []).map((p) => ({ id: p.id, can_remove: leads, added_by: "", added_by_id: null }))}
        openId={opened ? view.id : null}
        onOpen={show}
        isAdmin={leads}
        takesOff={chooses && !linked}
        about={(photo: EntryPhoto) => {
          const one = opened?.photos.find((p) => p.id === photo.id);
          const name = pickField(locale, one, "name");
          return {
            name,
            words: [pickField(locale, one, "village"), programme].filter(Boolean).join(", "),
            href: one?.number ? `/events/${event.slug}/people/${one.number}` : "",
            share: event.published ? { title: `${programme}: ${name}`, text: event.title, path: linkHref(event.slug, "photos", photo.id) } : null,
          };
        }}
        onChanged={async (id) => hide(id)}
      />
    </>
  );
}

/** The cards of one day. More come while somebody scrolls, and at the end it says so. */
export function CardList({
  list,
  event,
  head,
  without = "",
  extras = [],
  extra,
  newest = false,
  eager = false,
  onEarlier,
}: {
  list: List;
  event: ListEvent;
  /** The title of the day. */
  head?: React.ReactNode;
  /** The key of a card that stands elsewhere on the page. */
  without?: string;
  extras?: readonly { name: Extra; after: number }[];
  extra?: (name: Extra) => React.ReactNode;
  /** The list of the newest day. */
  newest?: boolean;
  /** Its first photo may be on the first screen. */
  eager?: boolean;
  /** Without it the day before is open already. */
  onEarlier?: (day: string) => void;
}) {
  const t = useTranslations("coverage");
  const end = React.useRef<HTMLDivElement>(null);
  const { more, failed, latest, showMore } = list;
  const cards = list.cards.filter((card) => card.key !== without);

  React.useEffect(() => {
    if (!end.current || !more || failed) return;
    const watch = new IntersectionObserver((seen) => seen.some((s) => s.isIntersecting) && showMore(), { rootMargin: AHEAD });
    watch.observe(end.current);
    return () => watch.disconnect();
  }, [more, failed, showMore, cards.length, latest]);

  return (
    <>
      <Cards cards={cards} event={event} now={list.now} hide={list.hide} head={head} row={withExtras(cards.length, more, extras)} extra={extra} eager={eager} />
      {more || list.waiting ? (
        <Box className="p-4">
          <div ref={end} />
          {failed ? (
            <div role="alert" className="space-y-3 text-center">
              <p>{t("failed")}</p>
              <button type="button" onClick={list.refresh} className={cn(OUTLINED, "w-full")}>
                {t("again")}
              </button>
            </div>
          ) : list.waiting ? (
            <LoadingBox className="h-40 rounded-xl bg-secondary" />
          ) : (
            <div aria-busy="true" className="h-40 animate-pulse rounded-xl bg-secondary" />
          )}
        </Box>
      ) : (
        <End list={list} empty={!cards.length} event={event} newest={newest} onEarlier={onEarlier} />
      )}
    </>
  );
}

/** A long list needs an end, and there the ways to everything else. */
function End({
  list,
  empty,
  event,
  newest,
  onEarlier,
}: {
  list: List;
  empty: boolean;
  event: ListEvent;
  newest: boolean;
  onEarlier?: (day: string) => void;
}) {
  const t = useTranslations("coverage");
  const tNav = useTranslations("nav");
  const tHome = useTranslations("eventHome");
  const locale = useLocale();
  const { day, earlier, now } = list;
  const today = !day || day === eventDay(new Date(now));
  const nothing = empty && (!newest || event.over);
  if (nothing && !(earlier && onEarlier)) return null;
  return (
    <div className="space-y-3.5 bg-secondary px-4 pb-6.5 pt-5.5 text-center lg:mb-5 lg:rounded-xl">
      {!nothing && (
        <p className="text-balance font-heading text-[19px] font-extrabold leading-[26px]">
          {empty ? t("empty") : today ? t("seen") : t("seenDay", { day: dayInWords(locale, day) })}
        </p>
      )}
      <div className="grid auto-cols-fr grid-flow-col gap-2.5 empty:hidden">
        {newest && event.schedule && (
          <Link href={`/events/${event.slug}/schedule`} className={OUTLINED}>
            {tNav("schedule")}
          </Link>
        )}
        {newest && (
          <Link href={`/events/${event.slug}/participants`} className={OUTLINED}>
            {tHome("findName")}
          </Link>
        )}
      </div>
      {earlier && onEarlier && (
        <button type="button" onClick={() => onEarlier(earlier)} className={cn(OUTLINED, "w-full")}>
          {t("earlier", { day: dayInWords(locale, earlier) })}
        </button>
      )}
    </div>
  );
}

/** `joined`: it follows the name of the event at once, without a grey band. */
export function DayTitle({ day, joined = false }: { day: string; joined?: boolean }) {
  const locale = useLocale();
  return (
    <h2 className={cn("px-4 pb-3 font-heading text-[20px] font-extrabold leading-[27px] lg:border-0 lg:px-0 lg:pt-0", joined ? "pt-1" : "border-t-8 border-secondary pt-3")}>
      {dayInWords(locale, day)}
    </h2>
  );
}

/** The cards of a day before, opened in place below the end of the newer one. */
export function EarlierDay({
  day,
  begin,
  event,
  onEarlier,
  ...place
}: { day: string; begin: number; event: ListEvent; onEarlier?: (day: string) => void } & CoveragePlace) {
  const list = useCoverage(event.slug, { day, begin, ...place });
  return (
    <section ref={list.listRef}>
      <DayTitle day={day} />
      <CardList list={list} event={event} onEarlier={onEarlier} />
    </section>
  );
}
