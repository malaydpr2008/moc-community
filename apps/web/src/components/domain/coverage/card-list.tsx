"use client";

import type { CoveragePhoto, EntryPhoto } from "@moc-community/api-client";
import { useLocale, useTranslations } from "next-intl";
import * as React from "react";

import { useAuth } from "@/components/domain/auth-provider";
import { useView } from "@/components/domain/control/use-view";
import { Box, Card, OUTLINED, type Around } from "@/components/domain/coverage/cards";
import { useCoverage } from "@/components/domain/coverage/use-coverage";
import { PhotoView } from "@/components/domain/photos/photo-view";
import { LoadingBox } from "@/components/ui/loading-box";
import { Link } from "@/i18n/routing";
import { orOffline } from "@/lib/connection";
import { dayInWords } from "@/lib/event-desk";
import { withExtras, type Extra } from "@/lib/events/coverage";
import { photoProblem } from "@/lib/events/entry-photos";
import { reportEntryPhoto } from "@/lib/events/entry-photos-api";
import { eventDay } from "@/lib/events/event-home";
import { choosesPhotos, leadsEvent } from "@/lib/leads";
import { pickField } from "@/lib/pick";
import { cn } from "@/lib/utils";

/** The next cards are asked for so many pixels before somebody reaches them. */
const AHEAD = "1200px 0px";

export interface ListEvent {
  id: string;
  slug: string;
  title: string;
  /** False for a test event: only staff can open it. */
  published: boolean;
  schedule: boolean;
}

type List = ReturnType<typeof useCoverage>;

/** The cards of one day, each complete, with the photo that somebody opens over the page. */
export function CardList({
  list,
  event,
  without = "",
  extras = [],
  extra,
  newest = false,
  onEarlier,
}: {
  list: List;
  event: ListEvent;
  /** The key of a card that stands elsewhere on the page. */
  without?: string;
  extras?: readonly { name: Extra; after: number }[];
  extra?: (name: Extra) => React.ReactNode;
  /** The list on top of the page: its first photo may be on the first screen. */
  newest?: boolean;
  /** Without it the day before is open already. */
  onEarlier?: (day: string) => void;
}) {
  const t = useTranslations("coverage");
  const tPhotos = useTranslations("photos");
  const tFind = useTranslations("findMatch");
  const locale = useLocale();
  const { session } = useAuth();
  const view = useView(true);
  const [problem, setProblem] = React.useState<Around["problem"]>(null);
  const end = React.useRef<HTMLDivElement>(null);
  const { more, failed, latest, showMore, hide, now } = list;
  const cards = list.cards.filter((card) => card.key !== without);
  const leads = leadsEvent(session, event.id);
  const chooses = choosesPhotos(session, event.id);

  React.useEffect(() => {
    if (!end.current || !more || failed) return;
    const watch = new IntersectionObserver((seen) => seen.some((s) => s.isIntersecting) && showMore(), { rootMargin: AHEAD });
    watch.observe(end.current);
    return () => watch.disconnect();
  }, [more, failed, showMore, cards.length, latest]);

  const opened = view.name === "photo" ? cards.find((c) => c.photos.some((p) => p.id === view.id)) : undefined;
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
  const ofOpened = (photo: EntryPhoto) => opened?.photos.find((p) => p.id === photo.id);

  return (
    <>
      {withExtras(cards.length, more, extras).map((name) =>
        typeof name === "number" ? (
          <Card key={cards[name].key} card={cards[name]} first={newest && name === 0} around={around} />
        ) : (
          <React.Fragment key={name}>{extra?.(name)}</React.Fragment>
        ),
      )}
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
      <PhotoView
        slug={event.slug}
        name=""
        photos={(opened?.photos ?? []).map((p) => ({ id: p.id, can_remove: leads, added_by: "", added_by_id: null }))}
        openId={opened ? view.id : null}
        onOpen={show}
        isAdmin={leads}
        takesOff={chooses}
        about={(photo) => {
          const one = ofOpened(photo);
          return {
            name: pickField(locale, one, "name"),
            words: [pickField(locale, one, "village"), pickField(locale, opened, "game"), pickField(locale, opened, "group")].filter(Boolean).join(", "),
            href: one?.number ? `/events/${event.slug}/people/${one.number}` : "",
          };
        }}
        onChanged={async (id) => hide(id)}
      />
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
  if (!newest && !(earlier && onEarlier) && empty) return null;
  return (
    <div className="space-y-3.5 bg-secondary px-4 pb-6.5 pt-5.5 text-center lg:mb-5 lg:rounded-xl">
      <p className="text-balance font-heading text-[19px] font-extrabold leading-[26px]">
        {empty ? t("empty") : today ? t("seen") : t("seenDay", { day: dayInWords(locale, day) })}
      </p>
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

export function DayTitle({ day }: { day: string }) {
  const locale = useLocale();
  return <h2 className="border-t-8 border-secondary px-4 py-3 font-heading text-[20px] font-extrabold leading-[27px] lg:border-0 lg:px-0 lg:pt-0">{dayInWords(locale, day)}</h2>;
}

/** The cards of a day before, opened in place below the end of the newer one. */
export function EarlierDay({ day, begin, event, onEarlier }: { day: string; begin: number; event: ListEvent; onEarlier?: (day: string) => void }) {
  const list = useCoverage(event.slug, { day, begin });
  return (
    <section ref={list.listRef}>
      <DayTitle day={day} />
      <CardList list={list} event={event} onEarlier={onEarlier} />
    </section>
  );
}
