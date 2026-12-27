"use client";

import type { Coverage, FestivalSections } from "@moc-community/api-client";
import * as React from "react";

import { PageDesk } from "@/components/domain/control/page-desk";
import { StaffBar } from "@/components/domain/control/staff-bar";
import { EventDay, useListEvent } from "@/components/domain/coverage/event-day";
import { FrontPhotosBar } from "@/components/domain/coverage/front-bar";
import { useCoverage } from "@/components/domain/coverage/use-coverage";
import { STEADY, useHeadHeight, useSeen, useSteady } from "@/components/domain/coverage/use-place";
import { OrganizationLine } from "@/components/domain/event-site/organization-line";
import { NoticeBand } from "@/components/domain/live/notices";
import type { useLiveFeed } from "@/components/domain/live/use-live-feed";
import { WriteNews } from "@/components/domain/news/write-news";
import { noticeKey, onTop } from "@/lib/events/coverage";
import type { HomePlan } from "@/lib/events/event-home";
import type { LocalFestivalRecord } from "@/lib/offline/db";

/**
 * The front page on event days, or when a site admin wants it (spec 075): everything that is on in one look, and
 * below it what has just happened, newest first. Every card is complete, so nobody has to open anything.
 * `entry`: the way to take part. `children`: the rest of the page.
 */
export function CoverageHome({
  festival,
  plan,
  sections,
  first,
  begin,
  live,
  entry,
  children,
}: {
  festival: LocalFestivalRecord;
  plan: HomePlan;
  sections: FestivalSections | null;
  first: Coverage | null;
  /** The time on the first picture, the same on the server and on the phone. */
  begin: number;
  live: ReturnType<typeof useLiveFeed>;
  entry?: React.ReactNode;
  children: React.ReactNode;
}) {
  const { slug } = festival;
  const { feed, refresh } = live;
  const list = useCoverage(slug, { first, begin });
  const root = React.useRef<HTMLDivElement>(null);
  const noticeBox = React.useRef<HTMLDivElement>(null);
  useHeadHeight(root);
  useSteady(root);

  const event = useListEvent({ event: festival, plan, schedule: Boolean(sections?.schedule) });
  const notice = onTop(feed?.notices ?? [], list.now);
  const key = noticeKey(notice);
  const seen = useSeen(noticeBox, key);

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
          <WriteNews slug={slug} festivalId={festival.id} journalists />
          <FrontPhotosBar slug={slug} festivalId={festival.id} />
        </div>
        <PageDesk slug={slug} festivalId={festival.id} onChanged={() => void refresh()} />
      </div>
      <OrganizationLine event={festival} className="px-4 pt-3 lg:px-0 lg:pb-5 lg:pt-0" />
      {event && <EventDay event={event} live={live} list={list} above={{ key, seen, box: noticeBox }} entry={entry} />}
      {children}
    </div>
  );
}
