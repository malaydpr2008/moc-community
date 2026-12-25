"use client";

import type { Coverage, FestivalSections } from "@moc-community/api-client";
import { ArrowUp } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import * as React from "react";

import { useAuth } from "@/components/domain/auth-provider";
import { PageDesk } from "@/components/domain/control/page-desk";
import { StaffBar } from "@/components/domain/control/staff-bar";
import { Board, useBoard } from "@/components/domain/coverage/board";
import { CardList, DayTitle, EarlierDay, type ListEvent } from "@/components/domain/coverage/card-list";
import { Box, SoonCard } from "@/components/domain/coverage/cards";
import { FrontPhotosBar } from "@/components/domain/coverage/front-bar";
import { useCoverage } from "@/components/domain/coverage/use-coverage";
import { STEADY, useHeadHeight, useSeen, useSteady } from "@/components/domain/coverage/use-place";
import { MemberCard } from "@/components/domain/event-site/member-card";
import { NoticeBand } from "@/components/domain/live/notices";
import type { useLiveFeed } from "@/components/domain/live/use-live-feed";
import { ChannelLine, useChannel } from "@/components/domain/site/channel";
import { dayInWords } from "@/lib/event-desk";
import { AWAY_MS, freshIn, noticeKey, onTop, soonOf, type Extra } from "@/lib/events/coverage";
import { eventDay } from "@/lib/events/dates";
import { timeInWords, type HomePlan } from "@/lib/events/event-home";
import { missingFields } from "@/lib/join";
import type { LocalFestivalRecord } from "@/lib/offline/db";
import { pickField } from "@/lib/pick";

/** So long without an answer the page says how old its numbers are. */
const OLD_MS = 60_000;
/** Between which cards the others stand. */
const SOON_AFTER = 4;
const MEMBER_AFTER = 8;
const CHANNEL_AFTER = 12;

/** The days before that somebody opened: they are still open when they come back from a match. */
const keptDays = new Map<string, { days: string[]; at: number }>();

/**
 * The front page on event days (spec 075): everything that is on in one look, and below it what has just
 * happened, newest first. Every card is complete, so nobody has to open anything. `children`: the rest of the page.
 */
export function CoverageHome({
  festival,
  plan,
  sections,
  first,
  begin,
  live,
  children,
}: {
  festival: LocalFestivalRecord;
  plan: HomePlan;
  sections: FestivalSections | null;
  first: Coverage | null;
  /** The time on the first picture, the same on the server and on the phone. */
  begin: number;
  live: ReturnType<typeof useLiveFeed>;
  children: React.ReactNode;
}) {
  const t = useTranslations("coverage");
  const tHome = useTranslations("eventHome");
  const locale = useLocale();
  const { session, isLoading } = useAuth();
  const { link: channel } = useChannel();
  const { slug } = festival;
  const { feed, checkedAt, offline, refresh } = live;
  const list = useCoverage(slug, { first, begin });
  const { slots, on, mine } = useBoard(slug, feed, list.renewed);
  const root = React.useRef<HTMLDivElement>(null);
  const noticeBox = React.useRef<HTMLDivElement>(null);
  useHeadHeight(root);
  useSteady(root);

  const [days, setDays] = React.useState<string[]>(() => {
    const found = keptDays.get(slug);
    return found && Date.now() - found.at < AWAY_MS ? found.days : [];
  });
  React.useEffect(() => () => void keptDays.set(slug, { days, at: Date.now() }), [slug, days]);

  // Only when the list is new anyway, so that nothing changes its place under the eyes of a reader.
  const [soonAfter, setSoonAfter] = React.useState(on ? SOON_AFTER : 0);
  const onNow = React.useRef(on);
  React.useEffect(() => {
    onNow.current = on;
  }, [on]);
  const known = feed !== null;
  React.useEffect(() => setSoonAfter(onNow.current ? SOON_AFTER : 0), [known, list.renewed]);

  // Without an answer the numbers stay, and the page says from when they are.
  const [old, setOld] = React.useState("");
  React.useEffect(() => {
    const at = checkedAt ?? (Date.parse(feed?.generated_at ?? "") || 0);
    setOld((offline || list.failed) && at && Date.now() - at > OLD_MS ? new Date(at).toISOString() : "");
  }, [offline, list.failed, list.now, checkedAt, feed]);

  const title = pickField(locale, festival, "title");
  const venue = pickField(locale, festival, "venue");
  const event: ListEvent = {
    id: festival.id,
    slug,
    title,
    published: festival.is_published !== false,
    schedule: Boolean(sections?.schedule),
  };
  const notice = onTop(feed?.notices ?? [], list.now);
  const noticeCard = noticeKey(notice);
  const seen = useSeen(noticeBox, noticeCard);
  const { cards, latest } = list;
  const fresh = React.useMemo(() => freshIn(cards, latest, seen), [cards, latest, seen]);
  const soon = soonOf(feed?.up_next ?? [], list.now);
  const joins = !isLoading && (!session.authenticated || !session.profile || missingFields(session.profile).length > 0);
  const extras = [
    ...(soon ? [{ name: "soon" as const, after: soonAfter }] : []),
    ...(joins ? [{ name: "member" as const, after: MEMBER_AFTER }] : []),
    ...(channel ? [{ name: "channel" as const, after: CHANNEL_AFTER }] : []),
  ];
  const extra = (name: Extra) => {
    if (name === "soon") return soon && <SoonCard soon={soon} slug={slug} schedule={event.schedule} />;
    if (name === "member")
      return (
        <Box>
          <MemberCard flat />
        </Box>
      );
    return (
      <Box className="p-3 lg:p-4">
        <ChannelLine text="live" />
      </Box>
    );
  };

  const take = () => {
    // An important notice is not in the list: it stands above everything.
    const important = Boolean(noticeCard) && Boolean(fresh?.ids.includes(noticeCard));
    list.take();
    // The new cards are there with the next picture.
    requestAnimationFrame(() => {
      if (important) window.scrollTo(0, 0);
      else list.listRef.current?.scrollIntoView();
      (important ? noticeBox : list.listRef).current?.focus({ preventScroll: true });
    });
  };
  const earlierOpen = (day: string) => setDays((d) => (d.includes(day) ? d : [...d, day]));
  const shownDay = list.day && list.day !== eventDay(new Date(list.now)) ? list.day : null;

  return (
    <div ref={root} className="-mx-4 -mt-5 sm:mx-auto sm:max-w-2xl lg:mt-0 lg:max-w-none">
      <div {...STEADY}>
        {notice && (
          <div ref={noticeBox} tabIndex={-1} className="px-4 pb-1 pt-4 outline-none lg:px-0 lg:pb-5 lg:pt-0">
            <NoticeBand key={notice.id} notices={[notice]} />
          </div>
        )}
        <div className="flex gap-2 px-4 pb-1 pt-3 empty:hidden lg:px-0 lg:pb-5 lg:pt-0 [&>*]:flex-1">
          <StaffBar slug={slug} festivalId={festival.id} />
          <FrontPhotosBar slug={slug} festivalId={festival.id} />
        </div>
        <PageDesk slug={slug} festivalId={festival.id} onChanged={() => void refresh()} />
      </div>

      <div className="lg:grid lg:grid-cols-[24rem_minmax(0,1fr)] lg:items-start lg:gap-10">
        <section
          {...STEADY}
          aria-label={tHome("onNow")}
          className="lg:sticky lg:top-[calc(var(--head,69px)+1.25rem)] lg:max-h-[calc(100vh-var(--head,69px)-2.5rem)] lg:overflow-y-auto lg:rounded-xl lg:border lg:border-border"
        >
          <div className="flex min-h-[58px] flex-col justify-center px-4 py-1 lg:py-3">
            <h1 className="flex items-center gap-2 font-heading text-[20px] font-extrabold leading-6">
              {on > 0 ? (
                <>
                  <span aria-hidden="true" className="h-[11px] w-[11px] shrink-0 rounded-full bg-primary" />
                  <span>
                    <span className="sr-only">{title}: </span>
                    {t("onNow", { count: on })}
                  </span>
                </>
              ) : (
                <span className="min-w-0 break-words">{title}</span>
              )}
            </h1>
            <p role="status" className="break-words leading-5 text-muted-foreground">
              {old
                ? t("old", { time: timeInWords(locale, old) })
                : [plan.of > 1 ? t("day", { day: plan.day, of: plan.of }) : dayInWords(locale, eventDay()), venue].filter(Boolean).join(", ")}
            </p>
          </div>
          <Board slots={slots} mine={mine} slug={slug} festivalId={festival.id} />
        </section>

        {/* On a phone this box is not there, so that the button can also stand at the end of the first screen, over the board. */}
        <div className="contents lg:block">
          <div
            role="status"
            className="pointer-events-none sticky bottom-[calc(8rem+env(safe-area-inset-bottom))] top-[calc(var(--head,57px)+8px)] z-30 flex h-0 items-start justify-center print:hidden lg:bottom-18"
          >
            {fresh && (
              <button
                type="button"
                onClick={take}
                className="pointer-events-auto inline-flex min-h-12 items-center gap-2 rounded-full bg-stone-900 px-5 font-bold text-white shadow-lg hover:bg-stone-800 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2 dark:bg-stone-100 dark:text-stone-900 dark:hover:bg-white"
              >
                <ArrowUp className="h-5 w-5 shrink-0" aria-hidden="true" />
                {t(`new.${fresh.kind}`, { count: fresh.ids.length })}
              </button>
            )}
          </div>
          <section ref={list.listRef} tabIndex={-1} aria-label={t("list")} className="scroll-mt-[var(--head,57px)] outline-none lg:scroll-mt-[calc(var(--head,69px)+1.25rem)]">
            {shownDay && <DayTitle day={shownDay} />}
            <CardList newest list={list} event={event} without={noticeCard} extras={extras} extra={extra} onEarlier={days.length ? undefined : earlierOpen} />
          </section>
          {days.map((day, i) => (
            <EarlierDay key={day} day={day} begin={list.now} event={event} onEarlier={i === days.length - 1 ? earlierOpen : undefined} />
          ))}
        </div>
      </div>
      {children}
    </div>
  );
}
