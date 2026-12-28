"use client";

import { useSearchParams } from "next/navigation";
import { useTranslations } from "next-intl";
import * as React from "react";

import { Go, Nothing, Waits } from "@/components/domain/event-desk/bits";
import { EntriesPage } from "@/components/domain/event-desk/entries";
import { FilesPage } from "@/components/domain/event-desk/files/page";
import { GamePage } from "@/components/domain/event-desk/game";
import { GamesPage } from "@/components/domain/event-desk/games";
import { MorePage } from "@/components/domain/event-desk/more";
import { SchedulePage } from "@/components/domain/event-desk/schedule";
import { SettingsPage } from "@/components/domain/event-desk/settings";
import { TodayPage } from "@/components/domain/event-desk/today";
import { useEventDesk } from "@/components/domain/event-desk/use-event-desk";
import { WinnersPage } from "@/components/domain/event-desk/winners";
import { useRouter } from "@/i18n/routing";
import { oldAddress, readDesk, type DeskPage } from "@/lib/event-desk";

const PAGES: Record<DeskPage, React.ComponentType> = {
  today: TodayPage,
  entries: EntriesPage,
  games: GamesPage,
  game: GamePage,
  winners: WinnersPage,
  files: FilesPage,
  schedule: SchedulePage,
  settings: SettingsPage,
  more: MorePage,
};

/** Spec 039: one event in the workspace. The address says which page; the frame around it knows the event. */
export function EventPage() {
  const t = useTranslations("desk");
  const router = useRouter();
  const search = useSearchParams();
  const { slug, festival } = useEventDesk();
  const { page, game } = readDesk(search);

  // Links and bookmarks from before still open what they named.
  React.useEffect(() => {
    const next = oldAddress(slug, search, window.location.hash, festival ? festival.modules : null);
    if (next) router.replace(next);
  }, [slug, search, festival, router]);
  React.useEffect(() => {
    // In new browsers scrollTo gives something back, which React would take for a clean-up.
    window.scrollTo(0, 0);
  }, [page, game]);

  if (festival === undefined) return <Waits />;
  if (festival === null) {
    return (
      <div className="space-y-4">
        <Nothing>{t("notFound")}</Nothing>
        <Go href="/work/events">{t("allEvents")}</Go>
      </div>
    );
  }
  const Page = PAGES[page];
  return <Page />;
}
