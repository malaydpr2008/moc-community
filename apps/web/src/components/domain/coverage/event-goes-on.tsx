"use client";

import * as React from "react";

import { PageDesk } from "@/components/domain/control/page-desk";
import { EventDay, useListEvent } from "@/components/domain/coverage/event-day";
import { useCoverage } from "@/components/domain/coverage/use-coverage";
import { STEADY, useHeadHeight, useSteady } from "@/components/domain/coverage/use-place";
import { LIVE_REFRESH_MS, RARELY_MS, useLiveFeed } from "@/components/domain/live/use-live-feed";
import { useSite } from "@/components/domain/site-provider";
import { orOffline } from "@/lib/connection";
import { fetchFestivalDetail } from "@/lib/events/api";
import { feedWithout } from "@/lib/events/coverage";
import { belowOf, type BelowAnswer, type EventBelow } from "@/lib/events/event-below";
import { cn } from "@/lib/utils";

interface OnTop {
  /** What stands on top of the page, as a key: the list below it is remembered under this name. */
  page: string;
  /** Its ids in the list and on the board, so that nothing is told twice. It must stay the same set. */
  top: ReadonlySet<string>;
  /** It is a match that is going on. */
  topRuns?: boolean;
  /** After staff changed something on this page. */
  onChanged?: () => void;
}

/** The event that goes on below. When the server could not read it, the phone asks with its own session. */
export function useBelow(slug: string, answer: BelowAnswer): EventBelow | null {
  const { coverage: choice } = useSite().site;
  const [asked, setAsked] = React.useState<EventBelow | null>(null);
  const asks = answer === "ask" && choice !== "hide";
  React.useEffect(() => {
    if (!asks) return;
    let active = true;
    const ask = async () => {
      const res = await orOffline(fetchFestivalDetail(slug));
      if (active && res.ok && res.data) setAsked(belowOf(res.data, choice));
    };
    void ask();
    window.addEventListener("online", ask);
    return () => {
      active = false;
      window.removeEventListener("online", ask);
    };
  }, [asks, slug, choice]);
  return answer === "ask" ? asked : answer;
}

function Below({ below, page, top, topRuns, onChanged }: { below: EventBelow } & OnTop) {
  const { slug, id } = below.event;
  const { phase } = below.plan;
  const event = useListEvent(below);
  const live = useLiveFeed(slug, phase === "after" ? RARELY_MS : LIVE_REFRESH_MS, below.feed);
  const list = useCoverage(slug, { first: below.first, begin: below.begin, page, top });
  const empty = !list.waiting && !list.cards.length && !list.more && !list.earlier;
  const rest = phase === "before" && live.feed ? feedWithout(live.feed, top) : null;
  // On event days an empty list says that something will come.
  const nothing = phase !== "during" && empty && !rest?.live?.length && !rest?.up_next?.length;
  return (
    <>
      <PageDesk
        slug={slug}
        festivalId={id}
        onChanged={() => {
          void live.refresh();
          onChanged?.();
        }}
      />
      {event && !nothing && (
        <div className="-mx-4 sm:mx-auto sm:max-w-2xl lg:max-w-none print:hidden">
          <EventDay event={event} live={live} list={list} page={page} top={top} topRuns={topRuns} />
        </div>
      )}
    </>
  );
}

/**
 * What somebody opened from a message stands on top, and below it the event goes on (spec 075, step 2): nobody has to
 * look for the rest. `below` null: only what stands on top, with the sheets of staff for `festivalId`.
 */
export function EventGoesOn({
  slug,
  below,
  festivalId,
  flush = false,
  children,
  ...onTop
}: {
  slug: string;
  below: EventBelow | null;
  festivalId?: string | null;
  /** A card of the list: on a phone it goes from edge to edge, and the next grey band follows at once. */
  flush?: boolean;
  children: React.ReactNode;
} & OnTop) {
  const root = React.useRef<HTMLDivElement>(null);
  useHeadHeight(root);
  useSteady(root);
  return (
    <div ref={root}>
      <div {...STEADY} className={cn("sm:mx-auto sm:max-w-2xl", flush ? "-mx-4 -mt-5 sm:mt-0" : below && "pb-6 lg:pb-10")}>
        {children}
      </div>
      {below ? (
        <Below below={below} {...onTop} />
      ) : (
        festivalId && <PageDesk slug={slug} festivalId={festivalId} onChanged={onTop.onChanged} />
      )}
    </div>
  );
}
