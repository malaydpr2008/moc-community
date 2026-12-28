"use client";

import type { LiveFeed, LiveItem } from "@moc-community/api-client";
import { ChevronDown } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import * as React from "react";

import { useAuth } from "@/components/domain/auth-provider";
import { StaffMatchButton } from "@/components/domain/control/staff-bar";
import { ManageButton } from "@/components/domain/event-site/match-row";
import { followsHere, useFollows } from "@/components/domain/live/use-follows";
import { Link } from "@/i18n/routing";
import { sideName } from "@/lib/draw";
import { BOARD_ROWS, firstBoard, mineFirst, nextBoard, scoreRow, withoutOver, type Cell, type Head, type Slot } from "@/lib/events/board";
import { manageHref } from "@/lib/events/desk-links";
import { chaseFrom } from "@/lib/events/live-score";
import { remembered } from "@/lib/events/remembered";
import { leadsEvent } from "@/lib/leads";
import { pickField } from "@/lib/pick";
import { cn } from "@/lib/utils";

const GLOW_MS = 6_000;

/** The rows as somebody left them to open a match: they come back to the same board. */
const kept = remembered<{ slots: Slot[]; feedAt: number }>();

const timeOf = (feed: LiveFeed | null) => Date.parse(feed?.generated_at ?? "") || 0;

/**
 * What is on now, as rows that keep their place. `renewed` counts how often the newest list was asked for:
 * what is over leaves then. `page`: what stands on top of the page; empty on the front page.
 */
export function useBoard(slug: string, feed: LiveFeed | null, renewed: number, page = "") {
  const place = `${slug}|${page}`;
  const { session, isLoading } = useAuth();
  const [asks, setAsks] = React.useState(false);
  React.useEffect(() => {
    // Only somebody who follows players, or who has entries, needs this request.
    if (!isLoading) setAsks(session.authenticated || followsHere(slug));
  }, [isLoading, session.authenticated, slug]);
  const { loaded, own, followed } = useFollows(slug, asks);

  const mine = React.useCallback(
    (item: LiveItem): "own" | "followed" | null => {
      const ids = [item.side_a_registration_id, item.side_b_registration_id].filter((id): id is string => Boolean(id));
      return ids.some((id) => own.includes(id)) ? "own" : ids.some((id) => followed.includes(id)) ? "followed" : null;
    },
    [own, followed],
  );
  const isMine = React.useCallback((item: LiveItem) => mine(item) !== null, [mine]);

  const [old] = React.useState(() => kept.get(place));
  const [slots, setSlots] = React.useState<Slot[]>(() => old?.slots ?? firstBoard(feed?.live ?? [], isMine));
  const feedAt = React.useRef(old?.feedAt ?? timeOf(feed));

  React.useEffect(() => {
    if (!feed || timeOf(feed) <= feedAt.current) return;
    feedAt.current = timeOf(feed);
    setSlots((s) => nextBoard(s, feed.live ?? [], feed.just_finished ?? [], isMine, Date.now()));
  }, [feed, isMine]);

  React.useEffect(() => {
    if (loaded) setSlots((s) => mineFirst(s, isMine));
  }, [loaded, isMine]);

  React.useEffect(() => {
    if (renewed) setSlots(withoutOver);
  }, [renewed]);

  const last = React.useRef(slots);
  React.useEffect(() => {
    last.current = slots;
  }, [slots]);
  React.useEffect(() => () => kept.set(place, { slots: last.current, feedAt: feedAt.current }), [place]);

  return { slots, on: slots.filter((s) => !s.over).length, mine };
}

/** A number that has just changed is marked for some seconds. */
function Num({ text, now }: Cell) {
  const [glows, setGlows] = React.useState(false);
  const before = React.useRef(text);
  React.useEffect(() => {
    if (before.current === text) return;
    before.current = text;
    setGlows(true);
    const timer = setTimeout(() => setGlows(false), GLOW_MS);
    return () => clearTimeout(timer);
  }, [text]);
  return (
    <span className="text-right">
      <span
        className={cn(
          "-mr-[5px] inline-block min-w-8 rounded-md px-[5px] font-heading text-[21px] font-extrabold leading-6 tabular-nums transition-colors motion-reduce:transition-none",
          now && "text-primary",
          glows && "bg-[#fbd9c6] dark:bg-[#5b2009]",
        )}
      >
        {text}
      </span>
    </span>
  );
}

/** One game: what and where, and each number in line with its side. */
function BoardRow({
  slot,
  slug,
  festivalId,
  mine,
  inGame,
}: {
  slot: Slot;
  slug: string;
  festivalId: string;
  mine: "own" | "followed" | null;
  inGame: boolean;
}) {
  const t = useTranslations("coverage");
  const tLive = useTranslations("live");
  const tScore = useTranslations("scoreBoard");
  const tChase = useTranslations("liveScoreboard");
  const locale = useLocale();
  const { session } = useAuth();
  const { item } = slot;
  const over = slot.over > 0;
  const match = item.kind === "match";
  const leads = leadsEvent(session, festivalId);

  const game = pickField(locale, item, "module_name");
  const group = pickField(locale, item, "category_name");
  const names = [
    sideName(pickField(locale, item, "side_a_name"), locale) || tLive("tbd"),
    sideName(pickField(locale, item, "side_b_name"), locale) || tLive("tbd"),
  ] as const;
  const performer = pickField(locale, item, "performer_name");
  const score = match ? scoreRow(item.score_payload, over) : null;
  const chase = match && !over ? chaseFrom(item.score_payload) : null;
  const winner = over ? (item.winner_side === "A" ? 0 : item.winner_side === "B" ? 1 : null) : null;

  const headText = (head: Head | null) => {
    if (!head) return "";
    if (head.word === "setN") return tScore("setN", { n: head.n });
    if (head.word === "overs") return tScore("overs", { overs: head.overs });
    return t(head.word);
  };
  // Another set is another column, so that its first point does not look like a change of the last one.
  const headKey = (head: Head | null, i: number) => (head ? `${head.word}${"n" in head ? head.n : ""}` : String(i));

  // On the page of the game its name stands above everything. There the group says which match this is.
  const about = (inGame && group) || game;
  const where = !match ? (performer ? t("onStage") : t("goingOn")) : item.place || (about === group ? "" : group);
  const what = (
    <span className="min-w-0 break-words leading-5">
      <strong>{about}</strong> <span className="inline-block text-muted-foreground">{where}</span>
      {mine && (
        <span className="ml-2 inline-block rounded-md bg-primary px-1.5 font-bold leading-5 text-primary-foreground">
          {t(mine === "followed" ? "follows" : match ? "yourMatch" : "yourTurn")}
        </span>
      )}
    </span>
  );

  const words = !match
    ? [performer, item.title_or_topic].filter(Boolean).join(", ")
    : over && winner !== null
      ? t("won", { name: names[winner] })
      : over && item.is_draw
        ? t("level", { a: names[0], b: names[1] })
        : names.join(" – ");
  // A game without points can have words of its own.
  const said = match && !over && !score && item.template_type !== "SETS_POINTS" ? item.score_summary : "";
  const heads = score?.heads ?? (over ? [{ word: "over" } as Head] : []);
  const shape = "grid min-h-12 min-w-0 flex-1 content-center items-center gap-x-3 px-4 py-[7px] hover:bg-secondary focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-ring";

  return (
    <li className={cn("border-t border-border", mine && "bg-accent")}>
      <div className="flex items-center">
        <Link
          href={match ? `/events/${slug}/matches/${item.id}` : `/events/${slug}/activities/${item.module_slug}`}
          className={shape}
          style={{ gridTemplateColumns: `minmax(0, 1fr)${" auto".repeat(heads.length)}` }}
        >
          {what}
          {heads.map((head, i) => (
            <span key={headKey(head, i)} className="min-w-10 whitespace-nowrap text-right leading-5 text-muted-foreground">
              {headText(head)}
            </span>
          ))}
          {score
            ? score.sides.map((cells, side) => (
                <React.Fragment key={side}>
                  <span className={cn("min-w-0 break-words leading-6", winner === side ? "font-bold" : "font-medium")}>{names[side]}</span>
                  {cells.map((cell, i) =>
                    cell ? (
                      <Num key={headKey(heads[i], i)} {...cell} />
                    ) : (
                      <span key={headKey(heads[i], i)} className="text-right leading-6 text-muted-foreground">
                        {t("notBatted")}
                      </span>
                    ),
                  )}
                </React.Fragment>
              ))
            : words && <span className={cn("col-span-full min-w-0 break-words leading-6", winner === null ? "font-medium" : "font-bold")}>{words}</span>}
          {said && <span className="col-span-full text-muted-foreground">{said}</span>}
          {chase && <span className="col-span-full font-semibold">{tChase("need", { runs: chase.need, balls: chase.balls })}</span>}
        </Link>
        {match && leads && (
          <div className="py-2 pl-1 pr-3">
            <ManageButton href={manageHref(item.id)} about={`${game}, ${names.join(" – ")}`} />
          </div>
        )}
      </div>
      {match && !leads && !over && (
        <StaffMatchButton slug={slug} festivalId={festivalId} matchId={item.id} status={item.status} className="mx-4 mb-3" />
      )}
    </li>
  );
}

/** Everything that is on, one below the other. Nothing is swiped sideways. */
export function Board({
  slots,
  mine,
  slug,
  festivalId,
  inGame = false,
}: {
  slots: Slot[];
  mine: (item: LiveItem) => "own" | "followed" | null;
  slug: string;
  festivalId: string;
  /** On the page of one game: the rows need not name it. */
  inGame?: boolean;
}) {
  const t = useTranslations("coverage");
  const [all, setAll] = React.useState(false);
  const more = slots.length - BOARD_ROWS;
  if (!slots.length) return null;
  return (
    <>
      <ul>
        {(all ? slots : slots.slice(0, BOARD_ROWS)).map((slot) => (
          <BoardRow key={slot.key} slot={slot} slug={slug} festivalId={festivalId} mine={mine(slot.item)} inGame={inGame} />
        ))}
      </ul>
      {!all && more > 0 && (
        <button
          type="button"
          onClick={() => setAll(true)}
          className="flex min-h-12 w-full items-center justify-center gap-2 border-t border-border font-bold text-primary hover:bg-secondary focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-ring"
        >
          {t("showMore", { count: more })}
          <ChevronDown className="h-5 w-5" aria-hidden="true" />
        </button>
      )}
    </>
  );
}
