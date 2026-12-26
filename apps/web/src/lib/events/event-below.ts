/** Spec 075, step 2: the event goes on below what somebody opened from a message. Pure: tested in plain Node. */
import type { Coverage, FestivalList, LiveFeed } from "@moc-community/api-client";

import { homePlan, type HomePlan } from "./event-home.ts";

/** What the page needs to know about the event. The whole answer of the server is a hundred times as long. */
export type EventFacts = Pick<FestivalList, "id" | "title" | "title_hi" | "venue" | "venue_hi" | "start_date" | "end_date" | "is_published"> & {
  slug: string;
};

export interface EventBelow {
  event: EventFacts;
  /** During the event with everything that is on, and after it with its last day. */
  plan: Pick<HomePlan, "phase" | "day" | "of">;
  schedule: boolean;
  first: Coverage | null;
  feed: LiveFeed | null;
  /** The time on the first picture. */
  begin: number;
}

/** null: nothing goes on below. "ask": the server could not read the event, so the phone asks for it. */
export type BelowAnswer = EventBelow | "ask" | null;

/** null before the event: there is nothing to see yet. */
export function belowOf(event: FestivalList, now: Date = new Date()): EventBelow | null {
  const { phase, day, of } = homePlan(event, null, now);
  if (phase === "before") return null;
  const { id, slug = "", title, title_hi, venue, venue_hi, start_date, end_date, is_published } = event;
  return {
    event: { id, slug, title, title_hi, venue, venue_hi, start_date, end_date, is_published },
    plan: { phase, day, of },
    schedule: false,
    first: null,
    feed: null,
    begin: now.getTime(),
  };
}
