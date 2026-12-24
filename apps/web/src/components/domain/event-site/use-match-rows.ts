"use client";

import { useLocale } from "next-intl";
import * as React from "react";

import type { ScheduleViewModel } from "@/components/domain/event-site/use-event-schedule";
import type { FestivalBundle } from "@/components/domain/event-site/use-festival-bundle";
import { matchRows, type EntryWords, type MatchRow } from "@/lib/events/find-match";
import { dateOfDay } from "@/lib/events/schedule-day";
import { dayOf } from "@/lib/live";

const NO_WORDS: EntryWords = new Map();

/** Every match, race and programme of the event, for the schedule and for the monitor. */
export function useMatchRows(
  bundle: FestivalBundle | null,
  schedule: ScheduleViewModel | null,
  words: EntryWords = NO_WORDS,
  inGroup?: ReadonlyMap<string, readonly string[]>,
): MatchRow[] {
  const locale = useLocale();
  const start = bundle?.festival.start_date ?? null;
  return React.useMemo(
    () =>
      matchRows(bundle ?? { modules: [], categories: [], matches: [], performances: [] }, schedule?.tracks ?? [], {
        locale,
        dayOf,
        dateOfDay: (day) => (start ? dateOfDay(start, day) : ""),
        entries: words,
        inGroup,
      }),
    [bundle, schedule, locale, start, words, inGroup],
  );
}
