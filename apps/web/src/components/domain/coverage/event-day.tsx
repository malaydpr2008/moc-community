"use client";

import { ArrowDown, ArrowUp } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import * as React from "react";

import { useAuth } from "@/components/domain/auth-provider";
import { Board, useBoard } from "@/components/domain/coverage/board";
import { CardList, Cards, DayTitle, EarlierDay, type ListEvent } from "@/components/domain/coverage/card-list";
import { Box, SoonCard } from "@/components/domain/coverage/cards";
import type { CoveragePlace, useCoverage } from "@/components/domain/coverage/use-coverage";
import { STEADY, usePassed } from "@/components/domain/coverage/use-place";
import { MemberCard } from "@/components/domain/event-site/member-card";
import type { useLiveFeed } from "@/components/domain/live/use-live-feed";
import { useWhatsApp, WhatsAppBox, WhatsAppButton } from "@/components/domain/site/whatsapp";
import { dayInWords } from "@/lib/event-desk";
import { feedWithout, freshIn, newsAsCard, newsKey, soonOf, type Extra } from "@/lib/events/coverage";
import { eventDay, formatDateRange } from "@/lib/events/dates";
import type { EventBelow } from "@/lib/events/event-below";
import { timeInWords } from "@/lib/events/event-home";
import { remembered } from "@/lib/events/remembered";
import { missingFields } from "@/lib/join";
import { pickField } from "@/lib/pick";
import { cn } from "@/lib/utils";

/** So long without an answer the page says how old its numbers are. */
const OLD_MS = 60_000;
/** Between which cards the others stand. */
const WHATSAPP_AFTER = 2;
const SOON_AFTER = 4;
const MEMBER_AFTER = 8;

/** The days before that somebody opened: they are still open when they come back from a match. */
const keptDays = remembered<string[]>();

/** The event as its cards need it, in the language of the reader. */
export function useListEvent(below: Pick<EventBelow, "event" | "plan" | "schedule"> | null): ListEvent | null {
  const t = useTranslations("coverage");
  const tHome = useTranslations("eventHome");
  const locale = useLocale();
  if (!below) return null;
  const { event, plan, schedule } = below;
  return {
    id: event.id,
    slug: event.slug,
    title: pickField(locale, event, "title"),
    venue: pickField(locale, event, "venue"),
    day:
      plan.phase !== "during"
        ? formatDateRange(locale, event.start_date, event.end_date) || tHome("dateSoon")
        : plan.of > 1
          ? t("day", { day: plan.day, of: plan.of })
          : dayInWords(locale, eventDay()),
    published: event.is_published !== false,
    schedule,
    begun: plan.phase !== "before",
    over: plan.phase === "after",
  };
}

/** The red notice of the front page. It is not in the list, because it stands above everything. */
export interface Above {
  key: string;
  /** Its key once somebody has had it on the screen. */
  seen: string;
  box: React.RefObject<HTMLDivElement | null>;
}

/**
 * Everything that is on in one look, and below it what has just happened, newest first (spec 075). The front page
 * is made of it, and it goes on below a match, a photo or news that somebody opened from a message.
 */
export function EventDay({
  event,
  live,
  list,
  page = "",
  top,
  topRuns = false,
  above,
  entry,
}: {
  event: ListEvent;
  live: ReturnType<typeof useLiveFeed>;
  list: ReturnType<typeof useCoverage>;
  /** The match on top of the page is going on. */
  topRuns?: boolean;
  above?: Above;
  /** Below the title: the way to take part. */
  entry?: React.ReactNode;
} & CoveragePlace) {
  const t = useTranslations("coverage");
  const tHome = useTranslations("eventHome");
  const locale = useLocale();
  const { session, isLoading } = useAuth();
  const whatsapp = useWhatsApp();
  const { slug, title } = event;
  const { checkedAt, offline } = live;
  // After the event nothing is on, also when somebody forgot to end a match.
  const feed = React.useMemo(
    () => (event.over ? null : live.feed && top ? feedWithout(live.feed, top) : live.feed),
    [event.over, live.feed, top],
  );
  const { slots, on, mine } = useBoard(slug, feed, list.renewed, page);
  const below = page !== "";

  const place = [slug, page].join("|");
  const [days, setDays] = React.useState<string[]>(() => keptDays.get(place) ?? []);
  React.useEffect(() => () => keptDays.set(place, days), [place, days]);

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

  const { cards, latest, earlier } = list;
  const fresh = React.useMemo(() => freshIn(cards, latest, above?.seen), [cards, latest, above?.seen]);
  const start = React.useRef<HTMLDivElement>(null);
  const passed = usePassed(start);
  const important = Boolean(above?.key && fresh?.ids.includes(above.key));
  const Arrow = passed || important ? ArrowUp : ArrowDown;
  const soon = soonOf(feed?.up_next ?? [], list.now);
  const joins = !isLoading && (!session.authenticated || !session.profile || missingFields(session.profile).length > 0);
  // Only what was not opened on this phone yet. The card stays when somebody comes back from it, and is gone the next time.
  const offers = !isLoading && [whatsapp.channel, whatsapp.group].some((way) => way && !way.opened);
  const [offered, setOffered] = React.useState(false);
  React.useEffect(() => {
    if (offers) setOffered(true);
  }, [offers]);
  const extras = [
    ...(offers || offered ? [{ name: "whatsapp" as const, after: WHATSAPP_AFTER }] : []),
    ...(soon ? [{ name: "soon" as const, after: soonAfter }] : []),
    ...(joins ? [{ name: "member" as const, after: MEMBER_AFTER }] : []),
  ];
  const extra = (name: Extra) => {
    if (name === "soon") return soon && <SoonCard soon={soon} slug={slug} schedule={event.schedule} begun={event.begun} />;
    if (name === "member")
      return (
        <Box>
          <MemberCard flat />
        </Box>
      );
    return (
      <Box className="p-3 lg:p-4">
        <WhatsAppBox />
      </Box>
    );
  };

  const take = () => {
    list.take();
    // The new cards are there with the next picture.
    requestAnimationFrame(() => {
      if (important) window.scrollTo(0, 0);
      else list.listRef.current?.scrollIntoView();
      (important ? above?.box : list.listRef)?.current?.focus({ preventScroll: true });
    });
  };
  const openDay = React.useCallback((day: string) => setDays((d) => (d.includes(day) ? d : [...d, day])), []);
  // When the newest day has nothing but what stands on top already, the day before comes by itself.
  const alone = below && latest !== null && !list.more && !cards.length && !days.length ? earlier : null;
  React.useEffect(() => {
    if (alone) openDay(alone);
  }, [alone, openDay]);

  const shownDay = list.day && list.day !== eventDay(new Date(list.now)) ? list.day : null;
  const pinned = list.pinned && !top?.has(newsKey(list.pinned)) ? list.pinned : null;
  const Title = below ? "h2" : "h1";
  const nowText = on === 0 ? "" : topRuns ? t("alsoOn") : t("onNow", { count: on });

  return (
    <div className={cn("lg:grid lg:grid-cols-[24rem_minmax(0,1fr)] lg:items-start lg:gap-10", below && "border-t-8 border-secondary lg:border-0")}>
      <section
        {...STEADY}
        aria-label={nowText ? tHome("onNow") : title}
        className="lg:sticky lg:top-[calc(var(--head,69px)+1.25rem)] lg:max-h-[calc(100vh-var(--head,69px)-2.5rem)] lg:overflow-y-auto lg:rounded-xl lg:border lg:border-border"
      >
        <div className="flex min-h-[58px] items-center justify-between gap-3 px-4 py-1 lg:py-3">
          <div className="min-w-0">
            <Title className="flex items-center gap-2 font-heading text-[20px] font-extrabold leading-6">
              {nowText ? (
                <>
                  <span aria-hidden="true" className="h-[11px] w-[11px] shrink-0 rounded-full bg-primary" />
                  <span>
                    {!below && <span className="sr-only">{title}: </span>}
                    {nowText}
                  </span>
                </>
              ) : (
                <span className="min-w-0 break-words">{title}</span>
              )}
            </Title>
            <p role="status" className="break-words leading-5 text-muted-foreground">
              {old
                ? t("old", { time: timeInWords(locale, old) })
                : [below && nowText ? title : "", event.day, below && nowText ? "" : event.venue].filter(Boolean).join(", ")}
            </p>
          </div>
          <WhatsAppButton />
        </div>
        {entry}
        <Board slots={slots} mine={mine} slug={slug} festivalId={event.id} />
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
              <Arrow className="h-5 w-5 shrink-0" aria-hidden="true" />
              {t(`new.${fresh.kind}`, { count: fresh.ids.length })}
            </button>
          )}
        </div>
        {/* Before the list, so that a tap on "new" leads to what is new. */}
        {pinned && <Cards cards={[newsAsCard(pinned)]} event={event} now={list.now} hide={list.hide} eager={!below} />}
        <div ref={start} />
        <section ref={list.listRef} tabIndex={-1} aria-label={t("list")} className="scroll-mt-[var(--head,57px)] outline-none lg:scroll-mt-[calc(var(--head,69px)+1.25rem)]">
          <CardList
            newest
            eager={!below && !pinned}
            list={list}
            event={event}
            head={shownDay && <DayTitle day={shownDay} joined={event.over} />}
            without={above?.key}
            extras={extras}
            extra={extra}
            onEarlier={days.length ? undefined : openDay}
          />
        </section>
        {days.map((day, i) => (
          <EarlierDay
            key={day}
            day={day}
            begin={list.now}
            event={event}
            page={page}
            top={top}
            onEarlier={i === days.length - 1 ? openDay : undefined}
          />
        ))}
      </div>
    </div>
  );
}
